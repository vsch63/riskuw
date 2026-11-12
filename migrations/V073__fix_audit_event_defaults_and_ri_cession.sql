-- V073__fix_audit_event_defaults_and_ri_cession.sql
-- Fix audit_event table: add defaults for id and event_id
-- Fix trg_auto_ri_cession() function - use product_codes instead of product_code, join to uw_case

-- 1. Add default values for audit_event.id and audit_event.event_id
ALTER TABLE audit_event ALTER COLUMN id SET DEFAULT gen_random_uuid();
ALTER TABLE audit_event ALTER COLUMN event_id SET DEFAULT gen_random_uuid();

-- 2. Fix get_ri_retention_limit() function - column is product_codes not product_code
DROP FUNCTION IF EXISTS get_ri_retention_limit(uuid, character varying);
CREATE OR REPLACE FUNCTION public.get_ri_retention_limit(
    p_tenant_id  uuid,
    p_product_code character varying
) RETURNS numeric
LANGUAGE plpgsql STABLE
AS $$
DECLARE
    v_limit numeric;
BEGIN
    SELECT COALESCE(r.retention_limit, 5000000)
    INTO   v_limit
    FROM   ri_reinsurer r
    WHERE  r.tenant_id    = p_tenant_id
    AND    (p_product_code = ANY(r.product_codes) OR r.product_codes IS NULL)
    AND    r.is_active     = true
    AND    (r.treaty_expiry_date IS NULL OR r.treaty_expiry_date > CURRENT_DATE)
    ORDER  BY r.retention_limit ASC
    LIMIT  1;

    RETURN COALESCE(v_limit, 5000000);
END;
$$;

-- 3. Fix trg_auto_ri_cession() function - join to uw_case for face_amount, product_code
DROP FUNCTION IF EXISTS trg_auto_ri_cession() CASCADE;
CREATE OR REPLACE FUNCTION public.trg_auto_ri_cession()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_case           record;
    v_reinsurer_id   integer;
    v_retention      numeric;
    v_cession_amount numeric;
BEGIN
    -- Only fire on final APPROVED decisions
    IF NEW.is_final = false OR NEW.outcome NOT ILIKE '%APPROVED%' THEN
        RETURN NEW;
    END IF;

    -- Load case for face_amount + product_code + tenant_id
    SELECT c.face_amount, c.product_code, c.tenant_id
    INTO   v_case
    FROM   uw_case c
    WHERE  c.id = NEW.case_id;

    IF NOT FOUND THEN
        RETURN NEW;
    END IF;

    -- Get retention threshold
    v_retention := public.get_ri_retention_limit(v_case.tenant_id, v_case.product_code);

    -- Only cede if face_amount > retention limit
    IF v_case.face_amount <= v_retention THEN
        RETURN NEW;
    END IF;

    v_cession_amount := v_case.face_amount - v_retention;

    -- Find active reinsurer
    SELECT id INTO v_reinsurer_id
    FROM   ri_reinsurer
    WHERE  tenant_id  = v_case.tenant_id
    AND    is_active   = true
    AND    (treaty_expiry_date IS NULL OR treaty_expiry_date > CURRENT_DATE)
    ORDER  BY retention_limit ASC
    LIMIT  1;

    IF v_reinsurer_id IS NULL THEN
        INSERT INTO audit_trail
            (event_category, event_type, actor_username, entity_type,
             entity_id, after_state, source)
        VALUES
            ('REINSURANCE', 'RI_CESSION_SKIPPED_NO_REINSURER',
             'system', 'uw_decision', NEW.id::text,
             jsonb_build_object(
                 'case_id',        NEW.case_id::text,
                 'face_amount',    v_case.face_amount,
                 'retention_used', v_retention
             ),
             'TRIGGER');
        RETURN NEW;
    END IF;

    -- Insert cession row  (case_id stored as text to match ri_cession.case_id varchar)
    INSERT INTO ri_cession
        (case_id, reinsurer_id, cession_type, face_amount, cession_amount,
         risk_class, treaty_reference, status, created_at)
    VALUES
        (NEW.case_id::text,
         v_reinsurer_id,
         'AUTOMATIC',
         v_case.face_amount,
         v_cession_amount,
         NEW.risk_class,
         'AUTO-' || to_char(now(), 'YYYYMMDD'),
         'PENDING',
         now())
    ON CONFLICT DO NOTHING;

    -- Audit
    INSERT INTO audit_trail
        (event_category, event_type, actor_username, entity_type,
         entity_id, after_state, source)
    VALUES
        ('REINSURANCE', 'RI_CESSION_CREATED',
         'system', 'uw_decision', NEW.id::text,
         jsonb_build_object(
             'case_id',         NEW.case_id::text,
             'reinsurer_id',    v_reinsurer_id,
             'face_amount',     v_case.face_amount,
             'cession_amount',  v_cession_amount,
             'retention_limit', v_retention
         ),
         'TRIGGER');

    RETURN NEW;
END;
$$;

-- 4. Re-create the trigger on uw_decision
DROP TRIGGER IF EXISTS trg_uw_decision_ri_cession ON uw_decision;
CREATE TRIGGER trg_uw_decision_ri_cession
    AFTER INSERT ON uw_decision
    FOR EACH ROW EXECUTE FUNCTION trg_auto_ri_cession();

-- 5. Ensure custom_variable_classes includes 'app' for session variables
-- This is a PostgreSQL configuration change that needs to be set in postgresql.conf
-- or via ALTER SYSTEM. For testing, we'll ensure the test role can use it.
-- Note: This requires superuser privileges and database restart to take effect.
-- The actual setting should be: ALTER SYSTEM SET custom_variable_classes = 'app';
-- Then: SELECT pg_reload_conf();