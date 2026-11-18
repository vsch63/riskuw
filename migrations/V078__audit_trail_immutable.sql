-- V078__audit_trail_immutable.sql
-- Add hash chain integrity and enforce append-only on audit_event and audit_trail

-- 1. Add hash chain columns to audit_event
ALTER TABLE audit_event ADD COLUMN IF NOT EXISTS prev_hash CHAR(64);
ALTER TABLE audit_event ADD COLUMN IF NOT EXISTS row_hash CHAR(64);

-- 2. Add hash chain columns to audit_trail
ALTER TABLE audit_trail ADD COLUMN IF NOT EXISTS prev_hash CHAR(64);
ALTER TABLE audit_trail ADD COLUMN IF NOT EXISTS row_hash CHAR(64);

-- 3. Trigger to set prev_hash AND row_hash on INSERT for audit_event
CREATE OR REPLACE FUNCTION set_audit_event_chain()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    -- Set prev_hash from previous row's row_hash (per tenant)
    SELECT row_hash INTO NEW.prev_hash
    FROM audit_event
    WHERE tenant_id = NEW.tenant_id
    ORDER BY occurred_at DESC
    LIMIT 1;

    -- Compute row_hash = sha256(id|tenant_id|event_type|occurred_at|prev_hash)
    NEW.row_hash := encode(
        sha256(
            concat_ws('|',
                NEW.id::text,
                NEW.tenant_id::text,
                NEW.event_type,
                NEW.occurred_at::text,
                COALESCE(NEW.prev_hash, '')
            )::bytea
        ),
        'hex'
    );
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_audit_event_chain ON audit_event;
CREATE TRIGGER trg_audit_event_chain
    BEFORE INSERT ON audit_event
    FOR EACH ROW EXECUTE FUNCTION set_audit_event_chain();

-- 4. Trigger to set prev_hash AND row_hash on INSERT for audit_trail
CREATE OR REPLACE FUNCTION set_audit_trail_chain()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    -- Set prev_hash from previous row's row_hash (global for audit_trail)
    SELECT row_hash INTO NEW.prev_hash
    FROM audit_trail
    ORDER BY occurred_at DESC
    LIMIT 1;

    -- Compute row_hash = sha256(id|event_id|event_category|event_type|occurred_at|prev_hash)
    NEW.row_hash := encode(
        sha256(
            concat_ws('|',
                NEW.id::text,
                NEW.event_id::text,
                NEW.event_category,
                NEW.event_type,
                NEW.occurred_at::text,
                COALESCE(NEW.prev_hash, '')
            )::bytea
        ),
        'hex'
    );
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_audit_trail_chain ON audit_trail;
CREATE TRIGGER trg_audit_trail_chain
    BEFORE INSERT ON audit_trail
    FOR EACH ROW EXECUTE FUNCTION set_audit_trail_chain();

-- 5. Immutable trigger for audit_event (prevent UPDATE/DELETE)
CREATE OR REPLACE FUNCTION audit_event_immutable() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
        RAISE EXCEPTION
            'audit_event is immutable — UPDATE and DELETE are not permitted';
    END;
    $$;

DROP TRIGGER IF EXISTS trg_audit_event_immutable ON audit_event;
CREATE TRIGGER trg_audit_event_immutable
    BEFORE DELETE OR UPDATE ON audit_event
    FOR EACH ROW EXECUTE FUNCTION audit_event_immutable();

-- 6. REVOKE UPDATE, DELETE on audit tables from riskuw_app
REVOKE UPDATE, DELETE ON audit_event FROM riskuw_app;
REVOKE UPDATE, DELETE ON audit_trail FROM riskuw_app;

-- 7. Partition audit_event by month for performance + immutability
-- Only if audit_event is already a partitioned table (not the case in existing deployments)
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_class c
        JOIN pg_partitioned_table p ON p.partrelid = c.oid
        WHERE c.relname = 'audit_event'
    ) THEN
        -- Base partitions (will be extended by maintenance job)
        CREATE TABLE IF NOT EXISTS audit_event_2026_11 PARTITION OF audit_event
            FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');

        CREATE TABLE IF NOT EXISTS audit_event_2026_12 PARTITION OF audit_event
            FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');

        CREATE TABLE IF NOT EXISTS audit_event_2027_01 PARTITION OF audit_event
            FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');
    END IF;
END $$;

-- 8. Create index on prev_hash for faster chain verification
CREATE INDEX IF NOT EXISTS idx_audit_event_prev_hash ON audit_event(prev_hash);
CREATE INDEX IF NOT EXISTS idx_audit_trail_prev_hash ON audit_trail(prev_hash);