"""
services/premium_engine.py
───────────────────────────
Configurable business formula calculation engine.

Executes a product's premium formula steps sequentially:
    result = 0
    for step in formula_steps ordered by seq_no:
        operand = resolve_parameter(step, applicant, uw_result)
        operand = operand * step.factor
        result  = apply_operator(result, step.operator, operand)

    For BASE_PREMIUM formulas, the result is an annual premium followed by
    modal-factor and GST calculations. For BENEFIT formulas, the result is a
    benefit amount and premium post-processing is deliberately skipped.

Usage:
    from backend.services.premium_engine import PremiumEngine
    engine = PremiumEngine(conn)
    result = engine.calculate(
        product_code = "IND-TERM-20",
        applicant    = { "age": 35, "gender": "M", "face_amount": 5000000, ... },
        uw_result    = { "net_debit_points": 50, "risk_class": "STANDARD" },
        mode         = "ANNUAL",   # ANNUAL | HALF_YEARLY | QUARTERLY | MONTHLY
    )
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any, Optional, Union

from backend.services.formula_context import (
    build_formula_context,
    get_context_field,
    resolve_context_field,
    resolve_lookup_field,
)

logger = logging.getLogger(__name__)

OPERATORS = {
    '+': lambda a, b: a + b,
    '-': lambda a, b: a - b,
    '*': lambda a, b: a * b,
    '/': lambda a, b: a / b if b != 0 else a,
    '%': lambda a, b: a * (b / 100),
    '>=': lambda a, b: a >= b,
    '<=': lambda a, b: a <= b,
    '>': lambda a, b: a > b,
    '<': lambda a, b: a < b,
    '!=': lambda a, b: a != b,
    '==': lambda a, b: a == b,
}

# Flow-control operators — handled specially in evaluate(), not in OPERATORS
FLOW_OPS = {"IF", "ELSE", "ENDIF", "GOTO"}

# uw_decision.approved_premium is NUMERIC(12,4). Keep an invalid or
# misconfigured formula from aborting the canonical application/case/decision
# transaction with PostgreSQL numeric overflow. Affected proposals are sent
# to review with a configuration error instead of losing the case entirely.
MAX_PERSISTABLE_ANNUAL_PREMIUM = 99_999_999.9999


class PremiumEngine:
    def __init__(self, conn, tenant_id=None):
        self.conn = conn
        self.tenant_id = tenant_id

    def calculate(
        self,
        product_code: str,
        applicant: dict,
        uw_result: dict,
        mode: str = "ANNUAL",
        formula_type: str = "BASE_PREMIUM",
    ) -> dict:
        """
        Calculate a product formula for an applicant.

        BASE_PREMIUM retains the existing premium response. BENEFIT returns
        ``benefit_amount``/``calculated_value`` and does not apply modal
        factors or GST. The formula is attached to a product by
        ``uw_formula.product_code``.
        Supports flow-control operators: IF, ELSE, ENDIF, GOTO.
        """
        result = {
            "product_code":      product_code,
            "mode":              mode,
            "formula_type":      formula_type,
            "steps_executed":    [],
            "base_result":       None,
            "calculated_value":  None,
            "benefit_amount":    None,
            "annual_premium":    None,
            "modal_premium":     None,
            "modal_factor":      1.0,
            "gst_first_year":    None,
            "gst_renewal":       None,
            "total_first_year":  None,
            "total_renewal":     None,
            "formula_found":     False,
            "error":             None,
        }

        try:
            # ── Get active formula ────────────────────────────────────────────
            formula = self._get_formula(product_code, formula_type)
            if not formula:
                result["error"] = f"No active {formula_type} formula for {product_code}"
                return result

            result["formula_found"] = True
            result["formula_name"]  = formula["formula_name"]

            # ── Execute steps with flow control ──────────────────────────────
            steps = self._get_steps(str(formula["id"]))
            if not steps:
                raise ValueError("Formula has no steps")
            blocks = []
            for step in steps:
                op = step["operator"]
                if op == "IF":
                    blocks.append(False)
                elif op == "ELSE":
                    if not blocks or blocks[-1]:
                        raise ValueError("Formula has an unmatched or duplicate ELSE")
                    blocks[-1] = True
                elif op == "ENDIF":
                    if not blocks:
                        raise ValueError("Formula has an unmatched ENDIF")
                    blocks.pop()
            if blocks:
                raise ValueError("Formula has an unterminated IF")
            accumulated = 0.0
            i = 0
            n = len(steps)
            step_failures = []
            iterations = 0
            max_iterations = max(100, n * 10)

            # Build context for condition evaluation (like SAR engine)
            context = self._build_context(applicant, uw_result, accumulated)

            while i < n:
                iterations += 1
                if iterations > max_iterations:
                    raise ValueError("Formula execution exceeded its safety limit; check for a GOTO cycle")
                step = steps[i]
                op = step["operator"]

                if op == "IF":
                    if self._eval_condition(step.get("condition"), context):
                        i += 1  # descend into THEN branch
                    else:
                        # Jump past the THEN branch to ELSE (enter it) or ENDIF.
                        found = self._find_block_end(steps, i)
                        if found is None:
                            break  # malformed block (no terminator) — stop
                        j, is_else = found
                        i = j + 1 if is_else else j
                    continue

                if op == "ELSE":
                    # Reached only after the THEN branch ran — jump to ENDIF.
                    found = self._find_block_end(steps, i)
                    if found is None:
                        break
                    i = found[0]  # terminator at this depth is ENDIF (not ELSE)
                    continue

                if op == "ENDIF":
                    i += 1
                    continue

                if op == "GOTO":
                    # Jump to the step with the target seq_no (stored in factor as integer)
                    target_seq = int(step["factor"])
                    for j, s in enumerate(steps):
                        if s["seq_no"] == target_seq:
                            i = j
                            break
                    else:
                        raise ValueError(f"GOTO target seq_no {target_seq} not found")
                    continue

                # Regular arithmetic/comparison step
                try:
                    # PREVIOUS_RESULT with '*' operator means "multiply accumulated by factor"
                    # Don't multiply resolved value by factor again — the factor IS the operand
                    if step["parameter_type"] == "PREVIOUS_RESULT" and step["operator"] == "*":
                        operand = float(step["factor"])
                    else:
                        operand = self._resolve_parameter(step, applicant, uw_result, accumulated, formula_type)
                        operand = operand * float(step["factor"])
                    if op == "/" and operand == 0:
                        raise ValueError("Division by zero")
                    prev = accumulated
                    accumulated = OPERATORS[step["operator"]](accumulated, operand)
                    import math
                    if not math.isfinite(accumulated):
                        raise ValueError("Formula produced a non-finite result")

                    # Update context with new accumulated value
                    context["previous_result"] = accumulated

                    result["steps_executed"].append({
                        "seq_no":      step["seq_no"],
                        "description": step["description"] or f"Step {step['seq_no']}",
                        "operator":    step["operator"],
                        "factor":      float(step["factor"]),
                        "parameter":   step["parameter_type"],
                        "context_key": step.get("context_key"),
                        "user_label":  step.get("user_label"),
                        "operand":     round(operand, 4),
                        "result":      round(accumulated, 4),
                    })
                except Exception as e:
                    logger.warning(f"Step {step['seq_no']} failed: {e}")
                    step_failures.append({"seq_no": step["seq_no"], "error": str(e)})
                    result["steps_executed"].append({
                        "seq_no":      step["seq_no"],
                        "description": step["description"] or f"Step {step['seq_no']}",
                        "error":       str(e),
                    })

                i += 1

            if step_failures:
                result["error"] = "Formula contains failed steps"
                result["step_failures"] = step_failures
                return result

            result["base_result"]       = round(accumulated, 2)
            result["calculated_value"]  = round(accumulated, 2)

            if formula_type == "BENEFIT":
                result["benefit_amount"] = round(accumulated, 2)
                return result

            result["annual_premium"] = round(accumulated, 2)
            if abs(result["annual_premium"]) > MAX_PERSISTABLE_ANNUAL_PREMIUM:
                raise ValueError(
                    "Formula annual premium exceeds the supported persisted "
                    f"maximum of {MAX_PERSISTABLE_ANNUAL_PREMIUM:,.4f}"
                )

            # ── Apply modal factor ────────────────────────────────────────────
            modal_factor = self._get_modal_factor(product_code, mode)
            result["modal_factor"]  = modal_factor
            result["modal_premium"] = round(accumulated * modal_factor, 2)

            # ── Apply GST ─────────────────────────────────────────────────────
            gst = self._get_gst_config(product_code)
            fy_gst_rate  = float(gst["first_year_rate"]) / 100 if gst else 0.18
            ren_gst_rate = float(gst["renewal_rate"])    / 100 if gst else 0.05

            result["gst_first_year"]   = round(result["modal_premium"] * fy_gst_rate, 2)
            result["gst_renewal"]      = round(result["modal_premium"] * ren_gst_rate, 2)
            result["total_first_year"] = round(result["modal_premium"] + result["gst_first_year"], 2)
            result["total_renewal"]    = round(result["modal_premium"] + result["gst_renewal"], 2)

            # Convenience: all modal amounts
            result["all_modes"] = self._calc_all_modes(accumulated, product_code, gst)

        except Exception as e:
            logger.error(f"PremiumEngine error: {e}", exc_info=True)
            result["error"] = str(e)
            # Downstream modal/tax errors must not leave a partially usable quote.
            for key in ("base_result", "calculated_value", "benefit_amount",
                        "annual_premium", "modal_premium", "gst_first_year",
                        "gst_renewal", "total_first_year", "total_renewal"):
                result[key] = None
            result.pop("all_modes", None)

        return result

    def _build_context(self, applicant: dict, uw_result: dict, previous_result: float) -> dict:
        """Build context dict for condition evaluation (like SAR engine)."""
        # Map gender: MALE=1, FEMALE=2
        gender = applicant.get("gender")
        if gender == "MALE":
            gender_val = 1
        elif gender == "FEMALE":
            gender_val = 2
        else:
            gender_val = 0

        # Map tobacco_status to smoker (0/1)
        tobacco = applicant.get("tobacco_status")
        smoker = 1 if tobacco == "CURRENT" or tobacco == "SMOKER" else 0

        # Allow any applicant field to be accessed directly in conditions
        # Explicit mappings (gender, smoker) take precedence over raw applicant fields
        context = {
            **applicant,
            "age": applicant.get("age", 0),
            "gender": gender_val,
            "smoker": smoker,
            "face_amount": applicant.get("face_amount", 0),
            "sum_assured": applicant.get("sum_assured", 0),
            "coverage_term_yrs": applicant.get("coverage_term_yrs", 0),
            "policy_term": applicant.get("policy_term", 0),
            "annual_income": applicant.get("annual_income", 0),
            "annual_salary": applicant.get("annual_salary", 0),
            "scheme_member_count": applicant.get("scheme_member_count", 0),
            "policy_reserve": applicant.get("policy_reserve", 0),
            "fund_value": applicant.get("fund_value", 0),
            "previous_result": previous_result,
            "net_debit_points": uw_result.get("net_debit_points", 0),
            "risk_class": uw_result.get("risk_class", ""),
        }
        context.update(build_formula_context(applicant, uw_result, previous_result))
        return context

    def _find_block_end(self, steps: list, start: int):
        """Forward scan from `start` for the first ELSE/ENDIF terminator at
        the same nesting depth as the IF/ELSE at `start`. Returns
        (index, is_else) or None if the block is malformed (unclosed)."""
        depth = 0
        for j in range(start + 1, len(steps)):
            op = steps[j]["operator"]
            if op == "IF":
                depth += 1
            elif op == "ELSE":
                if depth == 0:
                    return j, True
            elif op == "ENDIF":
                if depth == 0:
                    return j, False
                depth -= 1
        return None

    def _eval_condition(self, condition, context: dict) -> bool:
        """Evaluate a typed condition tree to a boolean. Missing / malformed
        conditions default to False (the step is not taken)."""
        if not isinstance(condition, dict) or not condition.get("clauses"):
            return False
        clauses = condition["clauses"]
        logic = str(condition.get("logic") or "AND").upper()
        results = [self._eval_clause(c, context) for c in clauses]
        verdict = any(results) if logic == "OR" else all(results)
        return (not verdict) if condition.get("negate") else verdict

    def _eval_clause(self, clause, context: dict) -> bool:
        """A clause is either a nested condition tree or a comparison."""
        if isinstance(clause, dict) and "clauses" in clause:
            return self._eval_condition(clause, context)

        field = clause.get("field")
        op = str(clause.get("op") or "EQ").upper()
        lhs = context.get(field)
        if lhs is None:
            return False  # missing input field — condition false (mirrors step skip)

        if op == "BETWEEN":
            lo = self._coerce(clause.get("min"))
            hi = self._coerce(clause.get("max"))
            val = self._coerce(lhs)
            if val is None or lo is None or hi is None:
                return False
            return lo <= val <= hi

        if op in ("IN", "NOT_IN"):
            # list membership — value is a list of comparable operands
            vals = clause.get("value")
            if not isinstance(vals, list):
                return False
            val = self._coerce(lhs)
            if val is None:
                return False
            matched = any(self._coerce(x) == val for x in vals if x is not None)
            return matched if op == "IN" else not matched

        if op in ("CONTAINS_ANY", "NOT_CONTAINS_ANY"):
            # array-field overlap — lhs is a list, value is a list; true when
            # any value appears in lhs. Used for multi-select fields
            # (e.g. hazard_types).
            vals = clause.get("value")
            if not isinstance(lhs, (list, tuple, set)) or not isinstance(vals, list):
                return False
            lhs_set = {self._coerce(x) for x in lhs if x is not None}
            rhs_set = {self._coerce(x) for x in vals if x is not None}
            overlap = bool(lhs_set & rhs_set)
            return overlap if op == "CONTAINS_ANY" else not overlap

        rhs = self._coerce(clause.get("value"))
        if rhs is None:
            return False
        val = self._coerce(lhs)
        if val is None:
            return False

        if op == "EQ":
            return val == rhs
        if op == "NEQ":
            return val != rhs
        if op == "GT":
            return val > rhs
        if op == "GTE":
            return val >= rhs
        if op == "LT":
            return val < rhs
        if op == "LTE":
            return val <= rhs
        if op == "STARTS_WITH":
            return isinstance(val, str) and isinstance(rhs, str) and val.startswith(rhs)
        if op == "ENDS_WITH":
            return isinstance(val, str) and isinstance(rhs, str) and val.endswith(rhs)
        return False  # unknown comparison op

    @staticmethod
    def _coerce(v):
        """Normalize a comparison operand for mixed numeric/string compares.
        Numeric strings become float; strings stay strings; other numbers
        become float."""
        if v is None:
            return None
        if isinstance(v, bool):
            return v
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v)
            except ValueError:
                return v
        return v

    # ── Parameter resolver ────────────────────────────────────────────────────

    def _resolve_parameter(
        self,
        step: dict,
        applicant: dict,
        uw_result: dict,
        previous_result: float,
        formula_type: str = "BASE_PREMIUM",
    ) -> float:
        ptype = step["parameter_type"]

        if ptype == "USER_VALUE":
            return float(step["user_value"] or 0)

        if ptype == "USER_LABEL":
            label = step.get("user_label")
            if not label:
                raise ValueError("USER_LABEL step has no user_label defined")
            # Look up from proposal inputs (flat field on applicant dict)
            val = applicant.get(label)
            if val is None:
                # Fall back to user_value as default
                val = step.get("user_value")
            if val is None:
                raise ValueError(f"USER_LABEL '{label}' not found in proposal inputs and no default set")
            return float(val)

        if ptype in ("SUM_ASSURED", "FACE_AMOUNT"):
            return float(applicant.get("face_amount") or applicant.get("sum_assured") or 0)

        if ptype == "DEBIT_POINTS":
            return float(uw_result.get("net_debit_points") or 0)

        if ptype == "POLICY_TERM":
            return float(applicant.get("coverage_term_yrs") or applicant.get("policy_term") or 0)

        if ptype == "ANNUAL_INCOME":
            return float(applicant.get("annual_income") or 0)

        if ptype == "AGE":
            return float(applicant.get("age") or 0)

        # System-level additions (V025) — shared across premium/FCL/SAR.
        if ptype == "ANNUAL_SALARY":
            return float(applicant.get("annual_salary") or 0)

        if ptype == "SCHEME_MEMBER_COUNT":
            return float(applicant.get("scheme_member_count") or 0)

        if ptype == "POLICY_RESERVE":
            return float(applicant.get("policy_reserve") or 0)

        if ptype == "FUND_VALUE":
            return float(applicant.get("fund_value") or 0)

        if ptype == "EMPLOYER_CODE":
            # Employer code is a string lookup key — must be resolved via a
            # REFERENCE_TABLE step (EXACT match), not used as a numeric operand.
            raise ValueError("EMPLOYER_CODE must be used via a REFERENCE_TABLE step")

        if ptype == "REFERENCE_TABLE":
            ref_table_id = step.get("reference_table_id")
            if not ref_table_id:
                raise ValueError("REFERENCE_TABLE step has no reference_table_id")
            key = resolve_lookup_field(
                step.get("user_label") or "age", applicant, uw_result, previous_result
            )
            return self._lookup_reference_table_value(str(ref_table_id), key)

        if ptype == "PREVIOUS_RESULT":
            return previous_result

        if ptype == "RATE_SCALE":
            scale_id = step.get("scale_id")
            if not scale_id:
                raise ValueError("RATE_SCALE step has no scale_id")
            return self._lookup_scale_value(str(scale_id), applicant, uw_result, formula_type)

        if ptype == "CONTEXT_FIELD":
            key = step.get("context_key")
            if not key:
                raise ValueError("CONTEXT_FIELD step has no context_key defined")
            # Validate the key against the shared registry before resolving it.
            get_context_field(key)
            value = resolve_context_field(key, applicant, uw_result, previous_result)
            if value is None:
                raise ValueError(f"Context field '{key}' is not available in the proposal")
            return float(value)

        raise ValueError(f"Unknown parameter_type: {ptype}")

    # ── Scale lookup ──────────────────────────────────────────────────────────

    def _lookup_scale_value(self, scale_id: str, applicant: dict, uw_result: dict, formula_type: str = "BASE_PREMIUM") -> float:
        """
        Look up the output value from a UW/Premium scale for this applicant.
        Matches tranches by parameters, then age-band for the value.
        For PREMIUM scales, matches risk_class against tranche's rating_category directly.

        For BENEFIT formulas using PREMIUM scales: since UW evaluation hasn't run yet,
        risk_class is not available. We fall back to parameter-based matching (like UW scales)
        or return an error if no parameters are defined.
        """
        today = date.today()
        cur   = self.conn.cursor()

        try:
            # Get scale info to determine scale_type and premium_output_type
            cur.execute(
                """
                SELECT scale_type, premium_output_type
                FROM uw_rate_scale
                WHERE id = %s::uuid
                """,
                (scale_id,),
            )
            scale_info = cur.fetchone()
            scale_type = scale_info[0] if isinstance(scale_info, tuple) else scale_info.get("scale_type")
            premium_output_type = scale_info[1] if isinstance(scale_info, tuple) else scale_info.get("premium_output_type")

            # Get valid tranches with rating_category
            cur.execute(
                """
                SELECT id::text, description, parameter_logic, rating_category
                FROM uw_scale_tranche
                WHERE scale_id = %s::uuid
                  AND effective_date <= %s
                  AND (expiry_date IS NULL OR expiry_date >= %s)
                ORDER BY sort_order
                """,
                (scale_id, today, today),
            )
            tranches = cur.fetchall()

            matched = []
            for t in tranches:
                tid   = str(t[0] if isinstance(t, tuple) else t["id"])
                logic = str(t[2] if isinstance(t, tuple) else t["parameter_logic"])
                tranche_rating_category = t[3] if isinstance(t, tuple) else t.get("rating_category")

                # For PREMIUM scales in BASE_PREMIUM (or other premium) formulas,
                # match risk_class against tranche's rating_category directly
                if scale_type == "PREMIUM" and tranche_rating_category and formula_type != "BENEFIT":
                    risk_class = self._map_applicant_value("risk_class", applicant, uw_result)
                    if risk_class is not None:
                        ok = str(risk_class).upper() == str(tranche_rating_category).upper()
                        if ok:
                            matched.append(tid)
                        continue  # Skip parameter-based matching for PREMIUM scales

                # For UW scales or PREMIUM scales without rating_category, use parameter-based matching
                cur.execute(
                    "SELECT parameter_name, min_value, max_value FROM uw_tranche_parameter WHERE tranche_id=%s::uuid",
                    (tid,),
                )
                params  = cur.fetchall()
                results = []

                for p in params:
                    if isinstance(p, tuple):
                        pname = p[0]
                        min_v = float(p[1]) if p[1] is not None else None
                        max_v = float(p[2]) if p[2] is not None else None
                    else:
                        pname = p.get("parameter_name")
                        min_v = float(p.get("min_value")) if p.get("min_value") is not None else None
                        max_v = float(p.get("max_value")) if p.get("max_value") is not None else None
                    app_val = self._map_applicant_value(pname, applicant, uw_result)

                    if app_val is None:
                        results.append(False)
                        continue

                    ok = True
                    try:
                        app_val_float = float(app_val)
                        if min_v is not None and app_val_float < min_v: ok = False
                        if max_v is not None and app_val_float > max_v: ok = False
                    except (ValueError, TypeError):
                        ok = False
                    results.append(ok)

                if not results:
                    continue
                if (all(results) if logic == "AND" else any(results)):
                    matched.append(tid)

            # Fallback: if no tranche matched risk_class, try to find STANDARD tranche
            # Only applies to PREMIUM scales in non-BENEFIT formulas (where risk_class matching was attempted)
            if len(matched) == 0 and scale_type == "PREMIUM" and formula_type != "BENEFIT":
                # Re-scan tranches for STANDARD rating_category that matches applicant's age
                age = applicant.get("age")
                for t in tranches:
                    tranche_rating_category = t[3] if isinstance(t, tuple) else t.get("rating_category")
                    if tranche_rating_category and str(tranche_rating_category).upper() == "STANDARD":
                        tid = str(t[0] if isinstance(t, tuple) else t["id"])
                        # Check if this tranche has an age-band detail for the applicant's age
                        if age is not None:
                            cur.execute(
                                """
                                SELECT 1 FROM uw_tranche_detail
                                WHERE tranche_id = %s::uuid AND age_from <= %s AND age_to >= %s
                                LIMIT 1
                                """,
                                (tid, int(age), int(age)),
                            )
                            if cur.fetchone():
                                matched.append(tid)
                                break
                        else:
                            matched.append(tid)
                            break

            if len(matched) != 1:
                if scale_type == "PREMIUM" and formula_type == "BENEFIT" and len(matched) == 0:
                    raise ValueError(
                        f"Scale {scale_id}: PREMIUM scales cannot be used in BENEFIT formulas "
                        f"because risk_class is not available at benefit calculation time. "
                        f"Use a UW scale (parameter-based) instead, or move the rate scale "
                        f"to a BASE_PREMIUM formula."
                    )
                raise ValueError(
                    f"Scale {scale_id}: expected 1 matching tranche, got {len(matched)}"
                )

            tid = matched[0]
            age = applicant.get("age")
            if age is None:
                raise ValueError("age required for scale lookup")

            cur.execute(
                """
                SELECT value FROM uw_tranche_detail
                WHERE tranche_id = %s::uuid AND age_from <= %s AND age_to >= %s
                ORDER BY sort_order LIMIT 1
                """,
                (tid, int(age), int(age)),
            )
            row = cur.fetchone()
            if not row:
                raise ValueError(f"No age-band detail found for age {age} in tranche {tid}")

            return float(row[0] if isinstance(row, tuple) else row["value"])

        finally:
            cur.close()

    def _lookup_reference_table_value(self, reference_table_id: str, key) -> float:
        """Generic uw_reference_table lookup (V025): BAND for numeric keys,
        EXACT for string keys. Returns 0.0 when no row matches."""
        cur = self.conn.cursor()
        try:
            cur.execute(
                """
                SELECT match_type, band_min, band_max, match_value, output_value
                FROM uw_reference_table_row
                WHERE reference_table_id = %s::uuid AND is_active = true
                ORDER BY sort_order, band_min NULLS LAST
                """,
                (reference_table_id,),
            )
            for r in cur.fetchall():
                row = dict(r) if hasattr(r, "keys") else {
                    "match_type": r[0], "band_min": r[1], "band_max": r[2],
                    "match_value": r[3], "output_value": r[4],
                }
                if row["match_type"] == "EXACT" and str(key) == str(row.get("match_value")):
                    return float(row["output_value"])
                if row["match_type"] == "BAND":
                    try:
                        nk = float(key)
                    except (TypeError, ValueError):
                        continue
                    lo = float(row["band_min"]) if row.get("band_min") is not None else None
                    hi = float(row["band_max"]) if row.get("band_max") is not None else None
                    if (lo is None or nk >= lo) and (hi is None or nk <= hi):
                        return float(row["output_value"])
            return 0.0
        finally:
            cur.close()

    def _map_applicant_value(self, pname: str, applicant: dict, uw_result: dict = None):
        """Map parameter names to applicant/uw_result field values."""
        # Direct match in applicant
        direct = applicant.get(pname)
        if direct is not None:
            return direct

        # Check uw_result for specific fields
        if uw_result and pname in uw_result and uw_result[pname] is not None:
            return uw_result[pname]

        derived = build_formula_context(applicant)
        if pname in derived and derived[pname] is not None:
            return derived[pname]

        aliases = {
            "gender":           lambda a: 1 if str(a.get("gender","")).upper() in ("M","MALE") else 2,
            "smoker":           lambda a: 1 if a.get("tobacco_status","NEVER") not in ("NEVER","NON_TOBACCO") else 0,
            "bmi":              lambda a: self._calc_bmi(a),
            "bp_systolic":      lambda a: a.get("systolic_bp"),
            "bp_diastolic":     lambda a: a.get("diastolic_bp"),
            "occupation_class": lambda a: int(a.get("occupation_class", 1)) if str(a.get("occupation_class","1")).isdigit() else 1,
            "policy_term":      lambda a: a.get("coverage_term_yrs"),
            "sum_assured":      lambda a: a.get("face_amount"),
            "family_history":   lambda a: 1 if (a.get("family_history") or {}).get("cardiovascular_before_60") else 0,
            "risk_class":       lambda a: uw_result.get("risk_class", "STANDARD") if uw_result else "STANDARD",
        }
        if pname in aliases:
            try:
                return aliases[pname](applicant)
            except Exception:
                return None
        return None

    def _calc_bmi(self, applicant: dict):
        h = applicant.get("height_inches")
        w = applicant.get("weight_lbs")
        if h and w and float(h) > 0:
            return round((float(w) / (float(h) ** 2)) * 703, 1)
        return None

    # ── DB helpers ────────────────────────────────────────────────────────────

    def _get_formula(self, product_code: str, formula_type: str) -> Optional[dict]:
        cur = self.conn.cursor()
        try:
            # First try product-specific formula
            cur.execute(
                """
                SELECT id, formula_name, description, product_code
                FROM uw_formula
                WHERE formula_type = %s
                  AND is_active = true
                  AND effective_date <= CURRENT_DATE
                  AND (expiry_date IS NULL OR expiry_date >= CURRENT_DATE)
                  AND product_code = %s
                  AND tenant_id IS NOT DISTINCT FROM %s::uuid
                ORDER BY effective_date DESC LIMIT 1
                """,
                (formula_type, product_code, self.tenant_id),
            )
            row = cur.fetchone()
            if row:
                if isinstance(row, tuple):
                    return {"id": row[0], "formula_name": row[1], "description": row[2]}
                return dict(row)

            # Fall back to system-level formula (product_code IS NULL)
            cur.execute(
                """
                SELECT id, formula_name, description, product_code
                FROM uw_formula
                WHERE formula_type = %s
                  AND is_active = true
                  AND effective_date <= CURRENT_DATE
                  AND (expiry_date IS NULL OR expiry_date >= CURRENT_DATE)
                  AND product_code IS NULL
                  AND tenant_id IS NOT DISTINCT FROM %s::uuid
                ORDER BY effective_date DESC LIMIT 1
                """,
                (formula_type, self.tenant_id),
            )
            row = cur.fetchone()
            if not row:
                return None
            if isinstance(row, tuple):
                return {"id": row[0], "formula_name": row[1], "description": row[2]}
            return dict(row)
        finally:
            cur.close()

    def _get_steps(self, formula_id: str) -> list[dict]:
        cur = self.conn.cursor()
        try:
            cur.execute(
                """
                SELECT seq_no, description, operator, factor,
                       parameter_type, user_value, user_label, scale_id::text,
                       reference_table_id::text, condition, context_key
                FROM uw_formula_step
                WHERE formula_id = %s::uuid
                ORDER BY seq_no
                """,
                (formula_id,),
            )
            rows = cur.fetchall()
            keys = ["seq_no","description","operator","factor",
                    "parameter_type","user_value","user_label","scale_id",
                    "reference_table_id", "condition", "context_key"]
            return [dict(zip(keys, r)) if isinstance(r, tuple) else dict(r) for r in rows]
        finally:
            cur.close()

    def _get_modal_factor(self, product_code: str, mode: str) -> float:
        cur = self.conn.cursor()
        try:
            cur.execute(
                "SELECT factor FROM premium_modal_factor WHERE product_code=%s AND mode=%s",
                (product_code, mode),
            )
            row = cur.fetchone()
            if row:
                return float(row[0] if isinstance(row, tuple) else row["factor"])
            # Default factors
            defaults = {"ANNUAL": 1.0, "HALF_YEARLY": 0.51, "QUARTERLY": 0.26, "MONTHLY": 0.09}
            return defaults.get(mode, 1.0)
        finally:
            cur.close()

    def _get_gst_config(self, product_code: str) -> Optional[dict]:
        cur = self.conn.cursor()
        try:
            cur.execute(
                "SELECT first_year_rate, renewal_rate FROM premium_gst_config WHERE product_code=%s AND is_active=true",
                (product_code,),
            )
            row = cur.fetchone()
            if not row:
                return None
            if isinstance(row, tuple):
                return {"first_year_rate": row[0], "renewal_rate": row[1]}
            return dict(row)
        finally:
            cur.close()

    def _calc_all_modes(self, annual_base: float, product_code: str, gst: Optional[dict]) -> dict:
        modes = {}
        fy_rate  = float(gst["first_year_rate"]) / 100 if gst else 0.18
        ren_rate = float(gst["renewal_rate"])    / 100 if gst else 0.05

        for mode in ("ANNUAL", "HALF_YEARLY", "QUARTERLY", "MONTHLY"):
            mf      = self._get_modal_factor(product_code, mode)
            modal   = round(annual_base * mf, 2)
            fy_gst  = round(modal * fy_rate, 2)
            ren_gst = round(modal * ren_rate, 2)
            modes[mode] = {
                "modal_premium":  modal,
                "total_first_year": round(modal + fy_gst, 2),
                "total_renewal":    round(modal + ren_gst, 2),
            }
        return modes

    def calculate_full_premium(
        self,
        product_code: str,
        applicant: dict,
        uw_result: dict,
        mode: str = "ANNUAL",
    ) -> dict:
        """
        Calculate full premium by chaining BASE_PREMIUM, SUBSTANDARD_LOADING,
        FLAT_EXTRA formulas, then applying modal factor and GST.
        """
        risk_class = uw_result.get("risk_class", "STANDARD")

        # 1. Calculate BASE_PREMIUM
        base_result = self.calculate(
            product_code=product_code,
            applicant=applicant,
            uw_result=uw_result,
            mode=mode,
            formula_type="BASE_PREMIUM",
        )

        if base_result.get("error"):
            return base_result

        base_premium = base_result.get("annual_premium", 0.0)

        # 2. Calculate SUBSTANDARD_LOADING if risk_class is a table rating
        substandard_loading = 0.0
        if risk_class and risk_class.startswith("TABLE_"):
            substandard_formula = self._get_formula(product_code, "SUBSTANDARD_LOADING")
            if substandard_formula:
                substandard_steps = self._get_steps(str(substandard_formula["id"]))
                if substandard_steps:
                    # Execute SUBSTANDARD_LOADING formula to get the table rating factor
                    # The formula returns the factor (e.g., 1.50 for TABLE_2)
                    accumulated = 0.0
                    context = self._build_context(applicant, uw_result, base_premium)

                    for step in substandard_steps:
                        op = step["operator"]
                        if op in FLOW_OPS:
                            continue  # Skip flow control for now

                        try:
                            if step["parameter_type"] == "PREVIOUS_RESULT" and step["operator"] == "*":
                                operand = float(step["factor"])
                            else:
                                operand = self._resolve_parameter(step, applicant, uw_result, base_premium, "SUBSTANDARD_LOADING")
                                operand = operand * float(step["factor"])

                            if op == "/" and operand == 0:
                                raise ValueError("Division by zero")

                            accumulated = OPERATORS[op](accumulated, operand)
                            import math
                            if not math.isfinite(accumulated):
                                raise ValueError("Formula produced a non-finite result")

                        except Exception as e:
                            logger.warning(f"Substandard loading step failed: {e}")
                            accumulated = 0.0
                            break

                    # The formula returns the table rating factor (e.g., 1.50 for TABLE_2)
                    # The loading amount is base_premium * (factor - 1.0)
                    table_rating_factor = accumulated
                    if table_rating_factor > 1.0:
                        substandard_loading = base_premium * (table_rating_factor - 1.0)

        # 3. Calculate FLAT_EXTRA
        flat_extra = 0.0
        flat_extra_formula = self._get_formula(product_code, "FLAT_EXTRA")
        if flat_extra_formula:
            flat_extra_steps = self._get_steps(str(flat_extra_formula["id"]))
            if flat_extra_steps:
                accumulated = 0.0
                context = self._build_context(applicant, uw_result, base_premium + substandard_loading)

                for step in flat_extra_steps:
                    op = step["operator"]
                    if op in FLOW_OPS:
                        continue

                    try:
                        if step["parameter_type"] == "PREVIOUS_RESULT" and step["operator"] == "*":
                            operand = float(step["factor"])
                        else:
                            operand = self._resolve_parameter(step, applicant, uw_result, base_premium + substandard_loading, "FLAT_EXTRA")
                            operand = operand * float(step["factor"])

                        if op == "/" and operand == 0:
                            raise ValueError("Division by zero")

                        accumulated = OPERATORS[op](accumulated, operand)
                        import math
                        if not math.isfinite(accumulated):
                            raise ValueError("Formula produced a non-finite result")

                    except Exception as e:
                        logger.warning(f"Flat extra step failed: {e}")
                        accumulated = 0.0
                        break

                flat_extra = accumulated

        # 4. Total annual premium
        annual_premium = base_premium + substandard_loading + flat_extra

        # 5. Apply modal factor and GST
        modal_factor = self._get_modal_factor(product_code, mode)
        modal_premium = round(annual_premium * modal_factor, 2)

        gst = self._get_gst_config(product_code)
        fy_gst_rate  = float(gst["first_year_rate"]) / 100 if gst else 0.18
        ren_gst_rate = float(gst["renewal_rate"])    / 100 if gst else 0.05

        gst_first_year = round(modal_premium * fy_gst_rate, 2)
        gst_renewal = round(modal_premium * ren_gst_rate, 2)
        total_first_year = round(modal_premium + gst_first_year, 2)
        total_renewal = round(modal_premium + gst_renewal, 2)

        # Build result similar to calculate()
        result = {
            "product_code":      product_code,
            "mode":              mode,
            "formula_type":      "FULL_PREMIUM",
            "steps_executed":    base_result.get("steps_executed", []),
            "base_result":       round(annual_premium, 2),
            "calculated_value":  round(annual_premium, 2),
            "annual_premium":    round(annual_premium, 2),
            "modal_factor":      modal_factor,
            "modal_premium":     modal_premium,
            "gst_first_year":    gst_first_year,
            "gst_renewal":       gst_renewal,
            "total_first_year":  total_first_year,
            "total_renewal":     total_renewal,
            "all_modes":         self._calc_all_modes(annual_premium, product_code, gst),
            "formula_found":     True,
            "formula_name":      "Full Premium Calculation",
            "error":             None,
        }

        # Add substandard and flat extra details
        if substandard_loading > 0:
            result["substandard_loading"] = round(substandard_loading, 2)
        if flat_extra > 0:
            result["flat_extra"] = round(flat_extra, 2)

        return result
