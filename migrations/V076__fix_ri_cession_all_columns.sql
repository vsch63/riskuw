-- V076__fix_ri_cession_all_columns.sql
-- Fix trg_auto_ri_cession() function - use ALL correct column names for ri_cession table
-- ri_cession columns: case_id, reinsurer_id, cession_type, gross_face_amount, retention_amount, ceded_amount,
--                     treaty_code, status, created_at
-- (no risk_class, no treaty_reference)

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
    -- Use correct column names: gross_face_amount, retention_amount, ceded_amount, treaty_code
    INSERT INTO ri_cession
        (case_id, reinsurer_id, cession_type, gross_face_amount, retention_amount, ceded_amount,
         treaty_code, status, created_at)
    VALUES
        (NEW.case_id::text,
         v_reinsurer_id,
         'AUTOMATIC',
         v_case.face_amount,
         v_retention,
         v_cession_amount,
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

-- Re-create the trigger on uw_decision
DROP TRIGGER IF EXISTS trg_uw_decision_ri_cession ON uw_decision;
CREATE TRIGGER trg_uw_decision_ri_cession
    AFTER INSERT ON uw_decision
    FOR EACH ROW EXECUTE FUNCTION trg_auto_ri_cession();
