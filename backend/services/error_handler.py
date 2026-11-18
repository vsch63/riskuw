"""
RiskUW - Error Handler Integration

Provides helper functions to raise HTTPExceptions with proper error codes
from the centralized error_codes registry.
"""

from fastapi import HTTPException, status
from typing import Optional, Any
from backend.services.error_codes import (
    ErrorCode,
    get_code,
    get_by_code_str,
    ErrorCategory,
    ErrorSeverity,
)


def raise_error(
    error_code: ErrorCode,
    detail: Optional[str] = None,
    status_code: Optional[int] = None,
    headers: Optional[dict[str, str]] = None,
) -> None:
    """
    Raise an HTTPException with the given error code.

    Args:
        error_code: The ErrorCode from error_codes registry
        detail: Optional additional detail (appends to error_code.description)
        status_code: Optional HTTP status code (default: 400 for ERROR, 200 for WARNING/INFO)
        headers: Optional response headers

    Raises:
        HTTPException with error_code in detail
    """
    # Determine HTTP status code from severity
    if status_code is None:
        if error_code.severity == ErrorSeverity.ERROR:
            status_code = status.HTTP_400_BAD_REQUEST
        elif error_code.severity == ErrorSeverity.WARNING:
            status_code = status.HTTP_400_BAD_REQUEST  # Still 400 but with warning flag
        else:  # INFO
            status_code = status.HTTP_200_OK

    # Build detail message
    message = error_code.description
    if detail:
        message = f"{message}: {detail}"

    # Include error code in response for frontend handling
    error_detail = {
        "error_code": error_code.code,
        "error_number": error_code.error_number,
        "category": error_code.category.value,
        "severity": error_code.severity.value,
        "message": message,
        "resolution_hint": error_code.resolution_hint,
    }

    raise HTTPException(status_code=status_code, detail=error_detail, headers=headers)


def raise_error_by_number(
    error_number: int,
    detail: Optional[str] = None,
    status_code: Optional[int] = None,
    headers: Optional[dict[str, str]] = None,
) -> None:
    """Raise HTTPException by error_number."""
    ec = get_code(error_number)
    if ec is None:
        raise HTTPException(status_code=500, detail=f"Unknown error number: {error_number}")
    raise_error(ec, detail, status_code, headers)


def raise_error_by_str(
    code_str: str,
    detail: Optional[str] = None,
    status_code: Optional[int] = None,
    headers: Optional[dict[str, str]] = None,
) -> None:
    """Raise HTTPException by error code string (e.g., 'AUTH_INVALID_CREDENTIALS')."""
    ec = get_by_code_str(code_str)
    if ec is None:
        raise HTTPException(status_code=500, detail=f"Unknown error code: {code_str}")
    raise_error(ec, detail, status_code, headers)


# ─── Convenience functions for common error patterns ─────────────────────

def raise_auth_error(
    code_str: str,
    detail: Optional[str] = None,
    headers: Optional[dict[str, str]] = None,
) -> None:
    """Raise authentication error with WWW-Authenticate header."""
    default_headers = {"WWW-Authenticate": "Bearer"}
    if headers:
        default_headers.update(headers)
    raise_error_by_str(code_str, detail, status.HTTP_401_UNAUTHORIZED, default_headers)


def raise_forbidden_error(
    code_str: str,
    detail: Optional[str] = None,
) -> None:
    """Raise forbidden (403) error."""
    raise_error_by_str(code_str, detail, status.HTTP_403_FORBIDDEN)


def raise_not_found_error(
    code_str: str,
    detail: Optional[str] = None,
) -> None:
    """Raise not found (404) error."""
    raise_error_by_str(code_str, detail, status.HTTP_404_NOT_FOUND)


def raise_validation_error(
    code_str: str,
    detail: Optional[str] = None,
) -> None:
    """Raise validation (400) error."""
    raise_error_by_str(code_str, detail, status.HTTP_400_BAD_REQUEST)


def raise_conflict_error(
    code_str: str,
    detail: Optional[str] = None,
) -> None:
    """Raise conflict (409) error."""
    raise_error_by_str(code_str, detail, status.HTTP_409_CONFLICT)


def raise_unprocessable_error(
    code_str: str,
    detail: Optional[str] = None,
) -> None:
    """Raise unprocessable entity (422) error."""
    raise_error_by_str(code_str, detail, status.HTTP_422_UNPROCESSABLE_ENTITY)


def raise_internal_error(
    code_str: str,
    detail: Optional[str] = None,
) -> None:
    """Raise internal server error (500)."""
    raise_error_by_str(code_str, detail, status.HTTP_500_INTERNAL_SERVER_ERROR)


# ─── Pre-configured common errors ───────────────────────────────────────

# Authentication
def raise_invalid_credentials(detail: Optional[str] = None) -> None:
    raise_auth_error("AUTH_INVALID_CREDENTIALS", detail)


def raise_account_locked(detail: Optional[str] = None) -> None:
    raise_auth_error("AUTH_ACCOUNT_LOCKED", detail)


def raise_mfa_required(detail: Optional[str] = None) -> None:
    raise_auth_error("AUTH_MFA_REQUIRED", detail)


def raise_mfa_invalid(detail: Optional[str] = None) -> None:
    raise_auth_error("AUTH_MFA_INVALID", detail)


def raise_token_expired(detail: Optional[str] = None) -> None:
    raise_auth_error("AUTH_TOKEN_EXPIRED", detail)


def raise_token_invalid(detail: Optional[str] = None) -> None:
    raise_auth_error("AUTH_TOKEN_INVALID", detail)


def raise_insufficient_permissions(detail: Optional[str] = None) -> None:
    raise_forbidden_error("AUTH_INSUFFICIENT_PERMISSIONS", detail)


def raise_tenant_mismatch(detail: Optional[str] = None) -> None:
    raise_forbidden_error("AUTH_TENANT_MISMATCH", detail)


def raise_user_inactive(detail: Optional[str] = None) -> None:
    raise_auth_error("AUTH_USER_INACTIVE", detail)


def raise_password_expired(detail: Optional[str] = None) -> None:
    raise_auth_error("AUTH_PASSWORD_EXPIRED", detail)


def raise_api_key_invalid(detail: Optional[str] = None) -> None:
    raise_auth_error("AUTH_API_KEY_INVALID", detail)


def raise_rate_limited(detail: Optional[str] = None) -> None:
    raise_error_by_str("AUTH_RATE_LIMITED", detail, status.HTTP_429_TOO_MANY_REQUESTS)


# Validation
def raise_missing_field(field: str) -> None:
    raise_validation_error("VALIDATION_MISSING_FIELD", f"Missing required field: {field}")


def raise_invalid_format(field: str, expected: str) -> None:
    raise_validation_error("VALIDATION_INVALID_FORMAT", f"Field '{field}' invalid format. Expected: {expected}")


def raise_out_of_range(field: str, min_val: Any = None, max_val: Any = None) -> None:
    detail = f"Field '{field}' out of range"
    if min_val is not None and max_val is not None:
        detail += f" (allowed: {min_val}-{max_val})"
    elif min_val is not None:
        detail += f" (min: {min_val})"
    elif max_val is not None:
        detail += f" (max: {max_val})"
    raise_validation_error("VALIDATION_OUT_OF_RANGE", detail)


def raise_invalid_enum(field: str, allowed: list[str]) -> None:
    raise_validation_error("VALIDATION_INVALID_ENUM", f"Field '{field}' must be one of: {allowed}")


def raise_duplicate_value(field: str, value: Any) -> None:
    raise_conflict_error("VALIDATION_DUPLICATE_VALUE", f"Duplicate value for '{field}': {value}")


def raise_cross_field_error(detail: str) -> None:
    raise_validation_error("VALIDATION_CROSS_FIELD", detail)


# Underwriting
def raise_rule_hard_stop(rule_name: str, detail: Optional[str] = None) -> None:
    msg = f"Rule '{rule_name}' triggered hard stop"
    if detail:
        msg += f": {detail}"
    raise_error_by_str("UW_RULE_HARD_STOP", msg)


def raise_rule_soft_stop(rule_name: str, detail: Optional[str] = None) -> None:
    msg = f"Rule '{rule_name}' triggered soft stop"
    if detail:
        msg += f": {detail}"
    raise_error_by_str("UW_RULE_SOFT_STOP", msg)


def raise_fcl_exceeded(detail: Optional[str] = None) -> None:
    raise_error_by_str("UW_FCL_EXCEEDED", detail)


def raise_nml_exceeded(detail: Optional[str] = None) -> None:
    raise_error_by_str("UW_NML_EXCEEDED", detail)


def raise_sar_exceeded(detail: Optional[str] = None) -> None:
    raise_error_by_str("UW_SAR_EXCEEDED", detail)


def raise_age_out_of_range(detail: Optional[str] = None) -> None:
    raise_error_by_str("UW_AGE_OUT_OF_RANGE", detail)


def raise_face_amount_out_of_range(detail: Optional[str] = None) -> None:
    raise_error_by_str("UW_FACE_AMOUNT_OUT_OF_RANGE", detail)


def raise_term_out_of_range(detail: Optional[str] = None) -> None:
    raise_error_by_str("UW_TERM_OUT_OF_RANGE", detail)


def raise_prem_term_exceeds_benefit(detail: Optional[str] = None) -> None:
    raise_error_by_str("UW_PREM_TERM_EXCEEDS_BENEFIT", detail)


def raise_product_not_found(product_code: str) -> None:
    raise_not_found_error("UW_PRODUCT_NOT_FOUND", f"Product not found: {product_code}")


def raise_product_inactive(product_code: str) -> None:
    raise_error_by_str("UW_PRODUCT_INACTIVE", f"Product inactive: {product_code}")


def raise_case_not_found(case_id: str) -> None:
    raise_not_found_error("UW_CASE_NOT_FOUND", f"Case not found: {case_id}")


def raise_decision_not_found(case_id: str) -> None:
    raise_not_found_error("UW_DECISION_NOT_FOUND", f"Decision not found for case: {case_id}")


def raise_override_not_authorized(detail: Optional[str] = None) -> None:
    raise_forbidden_error("UW_OVERRIDE_NOT_AUTHORIZED", detail)


def raise_override_reason_required(detail: Optional[str] = None) -> None:
    raise_error_by_str("UW_OVERRIDE_REASON_REQUIRED", detail)


def raise_requirements_outstanding(detail: Optional[str] = None) -> None:
    raise_error_by_str("UW_REQUIREMENTS_OUTSTANDING", detail)


# Data / Database
def raise_db_connection_failed(detail: Optional[str] = None) -> None:
    raise_internal_error("DB_CONNECTION_FAILED", detail)


def raise_db_query_timeout(detail: Optional[str] = None) -> None:
    raise_error_by_str("DB_QUERY_TIMEOUT", detail, status.HTTP_504_GATEWAY_TIMEOUT)


def raise_db_deadlock(detail: Optional[str] = None) -> None:
    raise_error_by_str("DB_DEADLOCK", detail, status.HTTP_409_CONFLICT)


def raise_db_constraint_violation(detail: Optional[str] = None) -> None:
    raise_conflict_error("DB_CONSTRAINT_VIOLATION", detail)


def raise_db_record_not_found(table: str, id_val: Any) -> None:
    raise_not_found_error("DB_RECORD_NOT_FOUND", f"{table} not found: {id_val}")


def raise_db_concurrent_modification(detail: Optional[str] = None) -> None:
    raise_conflict_error("DB_CONCURRENT_MODIFICATION", detail)


# Integration
def raise_smtp_connection_failed(detail: Optional[str] = None) -> None:
    raise_internal_error("INT_SMTP_CONNECTION_FAILED", detail)


def raise_smtp_auth_failed(detail: Optional[str] = None) -> None:
    raise_internal_error("INT_SMTP_AUTH_FAILED", detail)


def raise_smtp_send_failed(detail: Optional[str] = None) -> None:
    raise_internal_error("INT_SMTP_SEND_FAILED", detail)


def raise_vault_unsealed(detail: Optional[str] = None) -> None:
    raise_internal_error("INT_VAULT_UNSEALED", detail)


def raise_vault_auth_failed(detail: Optional[str] = None) -> None:
    raise_internal_error("INT_VAULT_AUTH_FAILED", detail)


def raise_vault_secret_not_found(secret_path: str) -> None:
    raise_internal_error("INT_VAULT_SECRET_NOT_FOUND", f"Secret not found: {secret_path}")


def raise_ollama_unavailable(detail: Optional[str] = None) -> None:
    raise_error_by_str("INT_OLLAMA_UNAVAILABLE", detail, status.HTTP_503_SERVICE_UNAVAILABLE)


def raise_ollama_timeout(detail: Optional[str] = None) -> None:
    raise_error_by_str("INT_OLLAMA_TIMEOUT", detail, status.HTTP_504_GATEWAY_TIMEOUT)


def raise_ollama_model_not_found(model: str) -> None:
    raise_error_by_str("INT_OLLAMA_MODEL_NOT_FOUND", f"Model not found: {model}")


def raise_reinsurer_api_failed(detail: Optional[str] = None) -> None:
    raise_internal_error("INT_REINSURER_API_FAILED", detail)


# System
def raise_config_missing(config_key: str) -> None:
    raise_internal_error("SYS_CONFIG_MISSING", f"Missing configuration: {config_key}")


def raise_file_not_found(file_path: str) -> None:
    raise_not_found_error("SYS_FILE_NOT_FOUND", f"File not found: {file_path}")


def raise_disk_full(detail: Optional[str] = None) -> None:
    raise_internal_error("SYS_DISK_FULL", detail)


def raise_memory_exhausted(detail: Optional[str] = None) -> None:
    raise_internal_error("SYS_MEMORY_EXHAUSTED", detail)


def raise_service_unavailable(service: str) -> None:
    raise_error_by_str("SYS_SERVICE_UNAVAILABLE", f"Service unavailable: {service}", status.HTTP_503_SERVICE_UNAVAILABLE)


def raise_unhandled_exception(detail: Optional[str] = None) -> None:
    raise_internal_error("SYS_UNHANDLED_EXCEPTION", detail)


# Formula
def raise_formula_not_found(product_code: str, formula_type: str) -> None:
    raise_not_found_error("FORMULA_NOT_FOUND", f"No {formula_type} formula for product: {product_code}")


def raise_formula_step_invalid(step: int, detail: str) -> None:
    raise_error_by_str("FORMULA_STEP_INVALID", f"Step {step}: {detail}")


def raise_formula_user_label_missing(label: str) -> None:
    raise_validation_error("FORMULA_USER_LABEL_MISSING", f"Missing user_label: {label}")


def raise_formula_ref_table_missing(table: str, key: str) -> None:
    raise_error_by_str("FORMULA_REF_TABLE_MISSING", f"Reference table '{table}' missing row for key: {key}")


def raise_formula_division_by_zero(detail: Optional[str] = None) -> None:
    raise_error_by_str("FORMULA_DIVISION_BY_ZERO", detail)


def raise_formula_infinite_loop(detail: Optional[str] = None) -> None:
    raise_error_by_str("FORMULA_INFINITE_LOOP", detail)


def raise_formula_max_iters_exceeded(detail: Optional[str] = None) -> None:
    raise_error_by_str("FORMULA_MAX_ITERS_EXCEEDED", detail)


def raise_formula_prem_calc_failed(detail: Optional[str] = None) -> None:
    raise_error_by_str("FORMULA_PREM_CALC_FAILED", detail)


def raise_formula_benefit_calc_failed(detail: Optional[str] = None) -> None:
    raise_error_by_str("FORMULA_BENEFIT_CALC_FAILED", detail)


# Copilot
def raise_copilot_context_build_failed(case_id: str, detail: Optional[str] = None) -> None:
    raise_error_by_str("COPILOT_CONTEXT_BUILD_FAILED", f"Case {case_id}: {detail}" if detail else f"Case {case_id}")


def raise_copilot_llm_unavailable(detail: Optional[str] = None) -> None:
    raise_error_by_str("COPILOT_LLM_UNAVAILABLE", detail, status.HTTP_503_SERVICE_UNAVAILABLE)


def raise_copilot_output_validation_failed(detail: Optional[str] = None) -> None:
    raise_error_by_str("COPILOT_OUTPUT_VALID_FAILED", detail)


def raise_copilot_rag_no_results(query: str) -> None:
    raise_error_by_str("COPILOT_RAG_NO_RESULTS", f"No results for query: {query}")


def raise_copilot_case_not_found(case_id: str) -> None:
    raise_not_found_error("COPILOT_CASE_NOT_FOUND", f"Case not found: {case_id}")


def raise_copilot_feature_disabled(feature: str) -> None:
    raise_error_by_str("COPILOT_FEATURE_DISABLED", f"Feature disabled: {feature}")


# Tenant
def raise_tenant_not_found(tenant_id: str) -> None:
    raise_not_found_error("TENANT_NOT_FOUND", f"Tenant not found: {tenant_id}")


def raise_tenant_inactive(tenant_id: str) -> None:
    raise_error_by_str("TENANT_INACTIVE", f"Tenant inactive: {tenant_id}")


def raise_tenant_quota_exceeded(detail: Optional[str] = None) -> None:
    raise_error_by_str("TENANT_QUOTA_EXCEEDED", detail, status.HTTP_429_TOO_MANY_REQUESTS)


# Config
def raise_config_missing_required(config_key: str) -> None:
    raise_internal_error("CONFIG_MISSING_REQUIRED", f"Missing required config: {config_key}")


def raise_config_invalid_value(config_key: str, value: Any) -> None:
    raise_error_by_str("CONFIG_INVALID_VALUE", f"Invalid value for '{config_key}': {value}")


# Security
def raise_csrf_failed(detail: Optional[str] = None) -> None:
    raise_forbidden_error("SEC_CSRF_FAILED", detail)


def raise_xss_detected(detail: Optional[str] = None) -> None:
    raise_forbidden_error("SEC_XSS_DETECTED", detail)


def raise_sql_injection_detected(detail: Optional[str] = None) -> None:
    raise_forbidden_error("SEC_SQL_INJECTION_DETECTED", detail)


def raise_path_traversal_detected(detail: Optional[str] = None) -> None:
    raise_forbidden_error("SEC_PATH_TRAVERSAL_DETECTED", detail)


# ─── Response wrapper for successful responses with error codes ─────────

def error_code_response(
    error_code: ErrorCode,
    data: Any = None,
    message: Optional[str] = None,
) -> dict:
    """
    Build a response dict that includes error_code metadata.
    Useful for responses that are technically successful but carry warnings.
    """
    return {
        "success": error_code.severity != ErrorSeverity.ERROR,
        "error_code": error_code.code,
        "error_number": error_code.error_number,
        "category": error_code.category.value,
        "severity": error_code.severity.value,
        "message": message or error_code.description,
        "resolution_hint": error_code.resolution_hint,
        "data": data,
    }


def warning_response(
    code_str: str,
    data: Any = None,
    message: Optional[str] = None,
) -> dict:
    """Build a warning response with error code metadata."""
    ec = get_by_code_str(code_str)
    if ec is None:
        return {"success": True, "data": data, "message": message}
    return error_code_response(ec, data, message)


def info_response(
    code_str: str,
    data: Any = None,
    message: Optional[str] = None,
) -> dict:
    """Build an info response with error code metadata."""
    ec = get_by_code_str(code_str)
    if ec is None:
        return {"success": True, "data": data, "message": message}
    return error_code_response(ec, data, message)