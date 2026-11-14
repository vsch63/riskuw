-- ─────────────────────────────────────────────────────────────────────────────
-- V051__audit_trail_integrity.sql
--
-- Makes audit_trail an append-only, tamper-evident ledger:
--   1. UPDATE/DELETE on audit_trail is rejected (legitimate ops changes go
--      through restore, which resets the whole blockchain, auditable in the
--      backup/restore logs).
--   2. Every inserted row carries prev_hash (the previous row's row_hash) and
--      row_hash = sha256('auditv1|' || prev_hash || '|' || <canonical row>).
--      The chain is strictly linear (a transaction advisory lock serializes
--      concurrent inserts). Verify with:
--          python3 scripts/admin/verify_audit_chain.py
--
-- Requires pgcrypto for digest() — available in the postgres:16-alpine image.
-- ─────────────────────────────────────────────────────────────────────────────

CREATE EXTENSION IF NOT EXISTS pgcrypto;

ALTER TABLE public.audit_trail
    ADD COLUMN IF NOT EXISTS prev_hash text,
    ADD COLUMN IF NOT EXISTS row_hash  text;

-- ── Canonical hash — trigger and verification MUST both use this ─────────────
CREATE OR REPLACE FUNCTION public.riskuw_audit_hash(prev_hash text, r public.audit_trail)
RETURNS text
LANGUAGE plpgsql IMMUTABLE
AS $BODY$
DECLARE
  v_payload text;
BEGIN
  v_payload :=
       'auditv1|'
    || COALESCE(prev_hash, '')      || '|'
    || r.id::text                    || '|'
    || COALESCE(r.event_id::text, '')   || '|'
    || COALESCE(r.occurred_at::text,'') || '|'
    || COALESCE(r.event_category, '')|| '|'
    || COALESCE(r.event_type, '')    || '|'
    || COALESCE(r.actor_username,'') || '|'
    || COALESCE(r.actor_role, '')    || '|'
    || COALESCE(r.actor_ip, '')      || '|'
    || COALESCE(r.tenant_id::text, '') || '|'
    || COALESCE(r.entity_type, '')   || '|'
    || COALESCE(r.entity_id, '')     || '|'
    || COALESCE(r.entity_ref, '')    || '|'
    || COALESCE(r.before_state::text,'') || '|'
    || COALESCE(r.after_state::text, '') || '|'
    || COALESCE(r.event_metadata::text,'') || '|'
    || COALESCE(r.outcome, 'SUCCESS')|| '|'
    || COALESCE(r.failure_reason, '')|| '|'
    || COALESCE(r.source, '');
  RETURN encode(digest(v_payload, 'sha256'), 'hex');
END;
$BODY$;

-- The initial schema installed a simpler append-only trigger.  It must be
-- removed while existing rows are backfilled with their chain hashes; the
-- replacement append-only trigger is installed below after the backfill.
DROP TRIGGER IF EXISTS trg_audit_immutable ON public.audit_trail;

-- ── Backfill existing rows into the chain (RUNS BEFORE append-only trigger) ──
DO $BODY$
DECLARE
  r public.audit_trail%ROWTYPE;
  v_prev text := '';
BEGIN
  FOR r IN SELECT * FROM public.audit_trail ORDER BY id LOOP
    UPDATE public.audit_trail
       SET prev_hash = v_prev,
           row_hash  = public.riskuw_audit_hash(v_prev, r)
     WHERE id = r.id;
    SELECT row_hash INTO v_prev FROM public.audit_trail WHERE id = r.id;
  END LOOP;
END
$BODY$;

-- ── Insert trigger: chain the new row + serialize concurrent writes ──────────
CREATE OR REPLACE FUNCTION public.riskuw_audit_trail_bi()
RETURNS trigger
LANGUAGE plpgsql
AS $BODY$
BEGIN
  -- Serialize inserts so the chain is strictly linear even under concurrency.
  PERFORM pg_advisory_xact_lock(hashtext('riskuw_audit_chain'));
  NEW.prev_hash := (SELECT row_hash FROM public.audit_trail ORDER BY id DESC LIMIT 1);
  NEW.row_hash  := public.riskuw_audit_hash(NEW.prev_hash, NEW);
  RETURN NEW;
END;
$BODY$;

DROP TRIGGER IF EXISTS trg_audit_trail_bi ON public.audit_trail;
CREATE TRIGGER trg_audit_trail_bi
    BEFORE INSERT ON public.audit_trail
    FOR EACH ROW EXECUTE FUNCTION public.riskuw_audit_trail_bi();

-- ── Append-only: hard-reject UPDATE/DELETE ───────────────────────────────────
CREATE OR REPLACE FUNCTION public.riskuw_audit_trail_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $BODY$
BEGIN
  RAISE EXCEPTION 'audit_trail is append-only: row % (event %) cannot be modified or deleted',
                  OLD.id, OLD.event_id;
END;
$BODY$;

DROP TRIGGER IF EXISTS trg_audit_trail_append_only ON public.audit_trail;
CREATE TRIGGER trg_audit_trail_append_only
    BEFORE UPDATE OR DELETE ON public.audit_trail
    FOR EACH ROW EXECUTE FUNCTION public.riskuw_audit_trail_append_only();

-- Optional convenience index for chain verification
CREATE INDEX IF NOT EXISTS idx_audit_trail_chain_id ON public.audit_trail (id);
