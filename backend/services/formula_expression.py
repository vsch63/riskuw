"""Parse user-friendly formula text into the existing formula-step model.

The formula engines deliberately execute typed steps rather than evaluating
arbitrary text.  This module is therefore an authoring adapter: it accepts a
small, safe arithmetic grammar and lowers supported expressions into the
``uw_formula_step`` shape used by the existing engines.

Examples::

    .01 x sum assured
    annual salary * 5
    sum assured * .01 + annual salary * .02

The step model represents a running total.  Simple linear expressions are
lowered directly, while supported sequential products such as
``sum_assured x rate_scale - 5000`` are expanded into several steps rather
than being silently changed.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
from typing import Iterable

from services.formula_context import CONTEXT_ALIASES, get_context_field


class FormulaExpressionError(ValueError):
    """Raised when direct formula text cannot be safely represented."""


# Numeric parameters that can be resolved by the current formula engines.
# EMPLOYER_CODE is intentionally absent: it is a string lookup key and must
# be used through a REFERENCE_TABLE step, not as an arithmetic operand.
PARAMETER_ALIASES = {
    "age": "AGE",
    "annual_income": "ANNUAL_INCOME",
    "annual_salary": "ANNUAL_SALARY",
    "base_rate": "RATE_SCALE",        # common alias for rate scale
    "coverage_term": "POLICY_TERM",
    "coverage_term_yrs": "POLICY_TERM",
    "debit_points": "DEBIT_POINTS",
    "face_amount": "FACE_AMOUNT",
    "fund_value": "FUND_VALUE",
    "member_count": "SCHEME_MEMBER_COUNT",
    "policy_reserve": "POLICY_RESERVE",
    "policy_term": "POLICY_TERM",
    "rate_scale": "RATE_SCALE",
    "scheme_member_count": "SCHEME_MEMBER_COUNT",
    "sum_assured": "SUM_ASSURED",
}

# FCL formulas are evaluated by the SAR FormulaEngine, whose context is
# intentionally narrower than PremiumEngine's applicant context.
FCL_PARAMETERS = {"AGE", "ANNUAL_SALARY", "SCHEME_MEMBER_COUNT"}
FCL_CONTEXT_KEYS = set(CONTEXT_ALIASES.values())

_PHRASE_ALIASES = (
    (r"\bscheme[\s_-]+member[\s_-]+count\b", "scheme_member_count"),
    (r"\bannual[\s_-]+salary\b", "annual_salary"),
    (r"\bannual[\s_-]+income\b", "annual_income"),
    (r"\bcoverage[\s_-]+term(?:[\s_-]+yrs?)?\b", "coverage_term"),
    (r"\bdebit[\s_-]+points\b", "debit_points"),
    (r"\bface[\s_-]+amount\b", "face_amount"),
    (r"\bfund[\s_-]+value\b", "fund_value"),
    (r"\bmember[\s_-]+count\b", "member_count"),
    (r"\bpolicy[\s_-]+reserve\b", "policy_reserve"),
    (r"\bpolicy[\s_-]+term\b", "policy_term"),
    (r"\bprevious[\s_-]+result\b", "previous_result"),
    (r"\brate[\s_-]+scale\b", "rate_scale"),
    (r"\bsum[\s_-]+assured\b", "sum_assured"),
    (r"\bcoverage[\s_-]+multiple\b", "coverage_multiple"),
    (r"\btotal[\s_-]+coverage\b", "total_coverage"),
    (r"\bexisting[\s_-]+coverage\b", "existing_coverage"),
    (r"\bsystolic[\s_-]+(?:bp|blood[\s_-]+pressure)\b", "systolic_bp"),
    (r"\bdiastolic[\s_-]+(?:bp|blood[\s_-]+pressure)\b", "diastolic_bp"),
    (r"\bhb?[\s_-]*a1c\b", "a1c"),
    (r"\ba1c\b", "a1c"),
    (r"\bbmi\b", "bmi"),
)

_NUMBER = r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_TOKEN_RE = re.compile(
    rf"(?P<number>{_NUMBER})|(?P<identifier>[A-Za-z_][A-Za-z0-9_]*)|"
    r"(?P<operator>[()+\-*/])"
)


@dataclass(frozen=True)
class _Token:
    kind: str
    value: str
    position: int


def _normalise_input(expression: str) -> str:
    value = expression.strip().replace("×", "*").replace("÷", "/").replace("−", "-")
    # A standalone x/X is the common business notation for multiplication.
    value = re.sub(r"(?<![A-Za-z0-9_])x(?![A-Za-z0-9_])", "*", value, flags=re.IGNORECASE)
    # Support dot notation like applicant.age -> age, financial.existing_coverage -> existing_coverage
    # This handles common prefixes: applicant., financial., policy., etc.
    value = re.sub(r"\b(?:applicant|financial|policy|uw|underwriting)\.([A-Za-z_][A-Za-z0-9_]*)\b",
                   lambda m: m.group(1), value, flags=re.IGNORECASE)
    for pattern, replacement in _PHRASE_ALIASES:
        value = re.sub(pattern, replacement, value, flags=re.IGNORECASE)
    return value


def _tokenise(expression: str) -> list[_Token]:
    tokens: list[_Token] = []
    position = 0
    while position < len(expression):
        if expression[position].isspace():
            position += 1
            continue
        match = _TOKEN_RE.match(expression, position)
        if not match:
            raise FormulaExpressionError(
                f"Unexpected character at position {position + 1}: "
                f"'{expression[position]}'"
            )
        kind = match.lastgroup
        assert kind is not None
        tokens.append(_Token(kind, match.group(kind), position))
        position = match.end()
    tokens.append(_Token("eof", "", len(expression)))
    return tokens


class _Parser:
    def __init__(self, tokens: list[_Token], user_labels: dict[str, str] | None = None):
        self.tokens = tokens
        self.index = 0
        self.user_labels = user_labels or {}

    def _current(self) -> _Token:
        return self.tokens[self.index]

    def _take(self) -> _Token:
        token = self._current()
        self.index += 1
        return token

    def parse(self):
        if self._current().kind == "eof":
            raise FormulaExpressionError("Formula cannot be empty")
        node = self._parse_add_subtract()
        token = self._current()
        if token.kind != "eof":
            raise FormulaExpressionError(
                f"Unexpected token '{token.value}' at position {token.position + 1}"
            )
        return node

    def _parse_add_subtract(self):
        node = self._parse_multiply_divide()
        while self._current().value in ("+", "-"):
            operator = self._take().value
            node = (operator, node, self._parse_multiply_divide())
        return node

    def _parse_multiply_divide(self):
        node = self._parse_unary()
        while self._current().value in ("*", "/"):
            operator = self._take().value
            node = (operator, node, self._parse_unary())
        return node

    def _parse_unary(self):
        if self._current().value in ("+", "-"):
            operator = self._take().value
            return ("unary" + operator, self._parse_unary())
        return self._parse_primary()

    def _parse_primary(self):
        token = self._take()
        if token.kind == "number":
            try:
                return ("number", Decimal(token.value))
            except InvalidOperation as exc:
                raise FormulaExpressionError(f"Invalid number '{token.value}'") from exc
        if token.kind == "identifier":
            name = token.value.lower()
            context_key = CONTEXT_ALIASES.get(name)
            if context_key:
                return ("context", context_key)
            if name not in PARAMETER_ALIASES:
                label_key = self.user_labels.get(name)
                if label_key:
                    return ("label", label_key)
                raise FormulaExpressionError(
                    f"Unknown formula input '{token.value}'. Use a supported basis "
                    "or an active numeric user label."
                )
            return ("variable", PARAMETER_ALIASES[name])
        if token.value == "(":
            node = self._parse_add_subtract()
            closing = self._take()
            if closing.value != ")":
                raise FormulaExpressionError(
                    f"Expected ')' at position {closing.position + 1}"
                )
            return node
        if token.kind == "eof":
            raise FormulaExpressionError("Formula ends where a value is required")
        raise FormulaExpressionError(
            f"Expected a number, basis, or '(' at position {token.position + 1}"
        )


def _merge(left: dict[str | None, Decimal], right: dict[str | None, Decimal], sign: int = 1):
    result = dict(left)
    for key, value in right.items():
        result[key] = result.get(key, Decimal("0")) + (value * sign)
        if result[key] == 0:
            del result[key]
    return result


def _scale(linear: dict[str | None, Decimal], factor: Decimal):
    return {key: value * factor for key, value in linear.items() if value * factor != 0}


def _linearise(node) -> dict[object, Decimal]:
    kind = node[0]
    if kind == "number":
        return {None: node[1]} if node[1] != 0 else {}
    if kind == "variable":
        return {node[1]: Decimal("1")}
    if kind == "context":
        return {("CONTEXT_FIELD", node[1]): Decimal("1")}
    if kind == "unary+":
        return _linearise(node[1])
    if kind == "unary-":
        return _scale(_linearise(node[1]), Decimal("-1"))

    left = _linearise(node[1])
    right = _linearise(node[2])
    if kind == "+":
        return _merge(left, right)
    if kind == "-":
        return _merge(left, right, -1)
    if kind == "*":
        if set(left) <= {None}:
            return _scale(right, left.get(None, Decimal("0")))
        if set(right) <= {None}:
            return _scale(left, right.get(None, Decimal("0")))
        raise FormulaExpressionError(
            "This formula multiplies two changing inputs. The sentence engine "
            "supports an input multiplied or divided by a fixed number, but "
            "not input × input."
        )
    if kind == "/":
        if any(key is not None for key in right):
            raise FormulaExpressionError(
                "A formula input cannot be used as a denominator inside a "
                "compound expression. Use a single basis as the denominator, "
                "or divide by a fixed number."
            )
        divisor = right.get(None, Decimal("0"))
        if divisor == 0:
            raise FormulaExpressionError("Formula cannot divide by zero")
        return _scale(left, Decimal("1") / divisor)
    raise FormulaExpressionError(f"Unsupported formula operator '{kind}'")


def _decimal_text(value: Decimal) -> str:
    if value == 0:
        return "0"
    text = format(value.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _validate_numeric_precision(values: Iterable[Decimal]) -> None:
    storage_quantum = Decimal("0.000001")
    for value in values:
        try:
            quantized = value.quantize(storage_quantum)
        except InvalidOperation as exc:
            raise FormulaExpressionError(
                "Formula values are too large or too precise for the "
                "NUMERIC(14,6) formula step range."
            ) from exc
        if quantized != value:
            raise FormulaExpressionError(
                "Formula values must have at most 6 decimal places because "
                "formula steps are stored with NUMERIC(14,6) precision."
            )
        if abs(value) >= Decimal("100000000"):
            raise FormulaExpressionError(
                "Formula values are too large for the formula step numeric range."
            )


def _product_parts(node):
    """Flatten a multiplication chain into numeric and basis factors."""
    kind = node[0]
    if kind == "*":
        left = _product_parts(node[1])
        right = _product_parts(node[2])
        return left + right if left is not None and right is not None else None
    if kind == "number":
        return [("number", node[1])]
    if kind == "variable":
        return [("variable", node[1])]
    if kind == "context":
        return [("context", node[1])]
    if kind == "label":
        return [("label", node[1])]
    if kind == "unary+":
        return _product_parts(node[1])
    if kind == "unary-":
        parts = _product_parts(node[1])
        return [("number", Decimal("-1"))] + parts if parts is not None else None
    return None


def _is_operand(node) -> bool:
    return node[0] in {"number", "variable", "context", "label"}


def _make_step(
    operator: str,
    parameter_type: str,
    *,
    factor: Decimal = Decimal("1"),
    user_value: Decimal | None = None,
    user_label: str | None = None,
    scale_id: str | None = None,
    context_key: str | None = None,
) -> dict:
    """Build an unsequenced sentence step."""
    if parameter_type == "USER_VALUE":
        description = f"{operator} {_decimal_text(user_value or Decimal('0'))}"
    elif parameter_type == "USER_LABEL":
        description = f"{operator} {_decimal_text(factor)} × {user_label}"
    elif parameter_type == "CONTEXT_FIELD":
        field = get_context_field(context_key or "")
        description = f"{operator} {_decimal_text(factor)} × {field.label}"
    else:
        description = f"{operator} {_decimal_text(factor)} × {parameter_type}"
    step = {
        "seq_no": 0,
        "description": description,
        "operator": operator,
        "factor": float(factor),
        "parameter_type": parameter_type,
        "user_value": float(user_value) if user_value is not None else None,
        "user_label": user_label,
        "scale_id": scale_id,
        "reference_table_id": None,
        "condition": None,
    }
    if context_key is not None:
        step["context_key"] = context_key
    return step


def _term_steps(
    node,
    operator: str,
    *,
    allow_multiple_inputs: bool,
    scale_id: str | None,
    rate_scale_output_type: str | None = None,
):
    """Lower one additive term into sentence steps.

    A term with multiple changing inputs is only safe as the first term in a
    running calculation.  For example, ``sum_assured x rate_scale`` can be
    represented as ``+ sum_assured`` followed by ``x rate_scale``; adding the
    same product after an existing result would multiply the whole result.
    """
    parts = _product_parts(node)
    if parts is None:
        raise FormulaExpressionError(
            "This formula contains a grouped expression that cannot be "
            "represented by the sentence engine."
        )
    coefficient = Decimal("1")
    variables: list[tuple[str, str | None, str | None]] = []
    for kind, value in parts:
        if kind == "number":
            coefficient *= value
        elif kind == "variable":
            variables.append((value, None, None))
        elif kind == "context":
            variables.append(("CONTEXT_FIELD", None, value))
        else:
            variables.append(("USER_LABEL", value, None))

    if len(variables) > 1 and not allow_multiple_inputs:
        raise FormulaExpressionError(
            "A product of two changing inputs can only be the initial "
            "calculation chain. Put it before any + or - terms."
        )

    if coefficient == 0:
        return [_make_step(operator, "USER_VALUE", user_value=Decimal("0"))]

    # Premium scales marked RATE_PER_THOUSAND return a rate per 1,000 of
    # sum assured.  Direct expressions such as "sum assured x rate scale"
    # should therefore include the /1000 conversion when lowered into the
    # running-total step model.  The step builder remains explicit and can
    # continue to use its existing 0.001 factor template.
    if (
        rate_scale_output_type == "RATE_PER_THOUSAND"
        and any(parameter_type == "RATE_SCALE" for parameter_type, _, _ in variables)
        and any(parameter_type in {"SUM_ASSURED", "FACE_AMOUNT"}
                for parameter_type, _, _ in variables)
        and coefficient != Decimal("0.001")
    ):
        coefficient *= Decimal("0.001")

    negative = coefficient < 0
    effective_operator = operator
    if negative:
        if operator == "+":
            effective_operator = "-"
        elif operator == "-":
            effective_operator = "+"
    magnitude = abs(coefficient)

    if not variables:
        return [_make_step(
            effective_operator, "USER_VALUE", user_value=magnitude,
        )]

    steps = [_make_step(
        effective_operator,
        variables[0][0],
        factor=magnitude,
        user_label=variables[0][1],
        context_key=variables[0][2],
        scale_id=scale_id if variables[0][0] == "RATE_SCALE" else None,
    )]
    for parameter_type, user_label, context_key in variables[1:]:
        steps.append(_make_step(
            "*",
            parameter_type,
            user_label=user_label,
            context_key=context_key,
            scale_id=scale_id if parameter_type == "RATE_SCALE" else None,
        ))
    return steps


def _append_operand_step(steps: list[dict], operator: str, node, scale_id: str | None):
    if node[0] == "number":
        steps.append(_make_step(operator, "USER_VALUE", user_value=node[1]))
    elif node[0] == "variable":
        steps.append(_make_step(
            operator,
            node[1],
            scale_id=scale_id if node[1] == "RATE_SCALE" else None,
        ))
    elif node[0] == "context":
        steps.append(_make_step(
            operator,
            "CONTEXT_FIELD",
            context_key=node[1],
        ))
    elif node[0] == "label":
        steps.append(_make_step(
            operator,
            "USER_LABEL",
            user_label=node[1],
        ))
    else:
        raise FormulaExpressionError(
            "Multiplication and division must use a single number or basis "
            "as the next sentence operand."
        )


def _lower_sequential(
    node,
    scale_id: str | None,
    rate_scale_output_type: str | None = None,
) -> list[dict]:
    """Lower expressions containing changing-input products.

    This preserves the running-total semantics of the existing engine. For
    example, ``1 x sum_assured x rate_scale - 5000`` becomes:
    ``+ sum_assured``, ``x rate_scale``, ``- 5000``.
    """
    kind = node[0]
    if kind in ("+", "-"):
        steps = _lower_sequential(node[1], scale_id, rate_scale_output_type)
        steps.extend(_term_steps(
            node[2], kind, allow_multiple_inputs=False, scale_id=scale_id,
            rate_scale_output_type=rate_scale_output_type,
        ))
        return steps

    if kind == "*":
        parts = _product_parts(node)
        if parts is not None:
            variables = [value for factor_kind, value in parts if factor_kind in {"variable", "context", "label"}]
            if len(variables) > 1:
                return _term_steps(
                    node, "+", allow_multiple_inputs=True, scale_id=scale_id,
                    rate_scale_output_type=rate_scale_output_type,
                )
        if _is_operand(node[2]):
            steps = _lower_sequential(node[1], scale_id, rate_scale_output_type)
            _append_operand_step(steps, "*", node[2], scale_id)
            return steps
        if _is_operand(node[1]):
            # Multiplication is commutative, so this supports e.g.
            # ``rate_scale x (sum_assured + 1000)`` as well.
            steps = _lower_sequential(node[2], scale_id, rate_scale_output_type)
            _append_operand_step(steps, "*", node[1], scale_id)
            return steps
        raise FormulaExpressionError(
            "A changing input can only multiply a single number or basis "
            "inside a direct formula."
        )

    if kind == "/":
        if not _is_operand(node[2]):
            raise FormulaExpressionError(
                "A formula denominator must be one number or basis input."
            )
        steps = _lower_sequential(node[1], scale_id, rate_scale_output_type)
        _append_operand_step(steps, "/", node[2], scale_id)
        return steps

    return _term_steps(
        node, "+", allow_multiple_inputs=False, scale_id=scale_id,
        rate_scale_output_type=rate_scale_output_type,
    )


def _contains_sequential_operation(node) -> bool:
    kind = node[0]
    if kind == "label":
        return True
    if kind in {"number", "variable", "context"}:
        return False
    if kind in {"unary+", "unary-"}:
        return _contains_sequential_operation(node[1])
    if kind == "/" and node[2][0] in {"variable", "context", "label"}:
        return True
    if kind == "*":
        left_parts = _product_parts(node[1])
        right_parts = _product_parts(node[2])
        left_has_input = left_parts is not None and any(k in {"variable", "context", "label"} for k, _ in left_parts)
        right_has_input = right_parts is not None and any(k in {"variable", "context", "label"} for k, _ in right_parts)
        if left_has_input and right_has_input:
            return True
    return _contains_sequential_operation(node[1]) or _contains_sequential_operation(node[2])


def _sequential_sentence(steps: list[dict]) -> str:
    parts = ["0"]
    for step in steps:
        operator = step["operator"]
        if step["parameter_type"] == "USER_VALUE":
            operand = _decimal_text(Decimal(str(step["user_value"])))
        elif step["parameter_type"] == "USER_LABEL":
            operand = f"input[{step['user_label']}]"
        elif step["parameter_type"] == "CONTEXT_FIELD":
            operand = f"context[{step.get('context_key')}]"
        else:
            operand = f"{_decimal_text(Decimal(str(step['factor'])))} × {step['parameter_type']}"
        parts.append(f" {operator} {operand}")
    return "".join(parts)


def _parameter_token(parameter):
    """Return (stored parameter_type, context_key) for a linear term."""
    if isinstance(parameter, tuple):
        return parameter
    return parameter, None


def parse_formula_expression(
    expression: str,
    formula_type: str | None = None,
    scale_id: str | None = None,
    user_label_keys: set[str] | dict[str, str] | None = None,
    rate_scale_output_type: str | None = None,
) -> dict:
    """Return generated sentence steps for a safe direct formula.

    ``formula_type`` is optional for callers that only need syntax parsing. If
    it is ``FCL``, the parameter set is restricted to the inputs available in
    the FCL evaluator so a formula cannot be saved only to be ignored later.
    """
    if not isinstance(expression, str) or not expression.strip():
        raise FormulaExpressionError("Formula cannot be empty")
    if len(expression) > 500:
        raise FormulaExpressionError("Formula must be 500 characters or fewer")

    normalised = _normalise_input(expression)
    if isinstance(user_label_keys, dict):
        label_lookup = {str(key).lower(): str(value) for key, value in user_label_keys.items()}
    else:
        label_lookup = {str(key).lower(): str(key) for key in (user_label_keys or set())}
    ast = _Parser(_tokenise(normalised), label_lookup).parse()
    formula_kind = formula_type.upper() if formula_type else None

    if _contains_sequential_operation(ast):
        steps = _lower_sequential(ast, scale_id, rate_scale_output_type)
        parameters = {
            step["parameter_type"]
            for step in steps
            if step["parameter_type"] != "USER_VALUE"
        }
        if "RATE_SCALE" in parameters and not scale_id:
            raise FormulaExpressionError(
                "Select a rate scale before applying a formula that uses "
                "RATE_SCALE."
            )
        if formula_kind == "FCL":
            unsupported = sorted(parameters - FCL_PARAMETERS - {"CONTEXT_FIELD"})
            if unsupported:
                names = ", ".join(unsupported)
                raise FormulaExpressionError(
                    f"{names} cannot be used in an FCL direct formula. FCL "
                    "formulas support age, annual salary, and scheme member count."
                )
        _validate_numeric_precision(
            Decimal(str(step["user_value"] if step["parameter_type"] == "USER_VALUE" else step["factor"]))
            for step in steps
        )
        for index, step in enumerate(steps, start=1):
            step["seq_no"] = index * 10
        return {
            "expression": expression.strip(),
            "normalized_expression": normalised,
            "rate_scale_output_type": rate_scale_output_type,
            "sentence": _sequential_sentence(steps),
            "steps": steps,
        }

    # A simple changing-basis denominator is representable by the existing
    # sentence engine: build the numerator first, then divide the running
    # result by that basis. For example, ``.01 / sum assured`` becomes:
    #   + 0.01, then / (1 × SUM_ASSURED)
    # More complex denominators such as ``/ (age + 1)`` remain rejected.
    division_parameter = None
    if ast[0] == "/" and ast[2][0] in {"variable", "context"}:
        linear = _linearise(ast[1])
        division_parameter = (
            ("CONTEXT_FIELD", ast[2][1])
            if ast[2][0] == "context" else ast[2][1]
        )
    else:
        linear = _linearise(ast)
    if not linear:
        linear = {None: Decimal("0")}

    if formula_kind == "FCL":
        unsupported = sorted({
            parameter for parameter in linear
            if parameter is not None
            and _parameter_token(parameter)[0] not in FCL_PARAMETERS
            and _parameter_token(parameter)[0] != "CONTEXT_FIELD"
        } | ({division_parameter} if division_parameter
             and _parameter_token(division_parameter)[0] not in FCL_PARAMETERS
             and _parameter_token(division_parameter)[0] != "CONTEXT_FIELD" else set()))
        if unsupported:
            names = ", ".join(unsupported)
            raise FormulaExpressionError(
                f"{names} cannot be used in an FCL direct formula. FCL formulas "
                "support age, annual salary, and scheme member count."
            )

    if any(_parameter_token(parameter)[0] == "RATE_SCALE"
           for parameter in linear if parameter is not None) and not scale_id:
        raise FormulaExpressionError(
            "Select a rate scale before applying a formula that uses RATE_SCALE."
        )

    _validate_numeric_precision(linear.values())

    steps = []
    sentence_parts = ["0"]
    seq_no = 10
    for parameter, coefficient in linear.items():
        negative = coefficient < 0
        magnitude = abs(coefficient)
        operator = "-" if negative else "+"
        if parameter is None:
            step = {
                "seq_no": seq_no,
                "description": f"{operator} {_decimal_text(magnitude)}",
                "operator": operator,
                "factor": 1.0,
                "parameter_type": "USER_VALUE",
                "user_value": float(magnitude),
                "user_label": None,
                "scale_id": scale_id if parameter == "RATE_SCALE" else None,
                "reference_table_id": None,
                "condition": None,
            }
            operand_text = _decimal_text(magnitude)
        else:
            parameter_type, context_key = _parameter_token(parameter)
            if parameter_type == "CONTEXT_FIELD":
                field = get_context_field(context_key or "")
                description = f"{operator} {_decimal_text(magnitude)} × {field.label}"
            else:
                description = f"{operator} {_decimal_text(magnitude)} × {parameter_type}"
            step = {
                "seq_no": seq_no,
                "description": description,
                "operator": operator,
                "factor": float(magnitude),
                "parameter_type": parameter_type,
                "user_value": None,
                "user_label": None,
                "scale_id": scale_id if parameter_type == "RATE_SCALE" else None,
                "reference_table_id": None,
                "condition": None,
            }
            if context_key is not None:
                step["context_key"] = context_key
            operand_text = f"({_decimal_text(magnitude)} × {parameter_type})"
        steps.append(step)
        sentence_parts.append(f" {operator} {operand_text}")
        seq_no += 10

    if division_parameter:
        parameter_type, context_key = _parameter_token(division_parameter)
        step = {
            "seq_no": seq_no,
            "description": f"/ 1 × {parameter_type}",
            "operator": "/",
            "factor": 1.0,
            "parameter_type": parameter_type,
            "user_value": None,
            "user_label": None,
            "scale_id": None,
            "reference_table_id": None,
            "condition": None,
        }
        if context_key is not None:
            step["context_key"] = context_key
        steps.append(step)
        sentence_parts.append(f" / (1 × {parameter_type})")

    return {
        "expression": expression.strip(),
        "normalized_expression": normalised,
        "rate_scale_output_type": rate_scale_output_type,
        "sentence": "".join(sentence_parts),
        "steps": steps,
    }
