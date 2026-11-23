-- V100: Add step_count column to uw_formula for efficient formula listing
-- This avoids correlated subquery or JOIN on uw_formula_step which has no RLS
-- and would scan all steps across all tenants.

ALTER TABLE public.uw_formula
ADD COLUMN IF NOT EXISTS step_count integer NOT NULL DEFAULT 0;

COMMENT ON COLUMN public.uw_formula.step_count IS 'Number of steps in this formula. Maintained by trigger on uw_formula_step.';

-- Create trigger function to maintain step_count
CREATE OR REPLACE FUNCTION public.trg_update_formula_step_count()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF (TG_OP = 'INSERT') THEN
        UPDATE public.uw_formula
        SET step_count = step_count + 1
        WHERE id = NEW.formula_id;
        RETURN NEW;
    ELSIF (TG_OP = 'DELETE') THEN
        UPDATE public.uw_formula
        SET step_count = step_count - 1
        WHERE id = OLD.formula_id;
        RETURN OLD;
    END IF;
    RETURN NULL;
END;
$$;

-- Create trigger on uw_formula_step
DROP TRIGGER IF EXISTS trg_uw_formula_step_count ON public.uw_formula_step;
CREATE TRIGGER trg_uw_formula_step_count
AFTER INSERT OR DELETE ON public.uw_formula_step
FOR EACH ROW EXECUTE FUNCTION public.trg_update_formula_step_count();

-- Backfill step_count for existing formulas
UPDATE public.uw_formula f
SET step_count = (
    SELECT COUNT(*)
    FROM public.uw_formula_step s
    WHERE s.formula_id = f.id
);