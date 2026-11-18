"""
RiskUW - System Error Codes

Centralized error code definitions for consistent error handling across the platform.

Error Number Ranges:
- 1000-1999: Authentication & Authorization
- 2000-2999: Validation & Input Errors
- 3000-3999: Business Logic / Underwriting Rules
- 4000-4999: Data & Database Errors
- 5000-5999: External Integration / Notification Errors
- 6000-6999: System / Infrastructure Errors
- 7000-7999: Batch Processing Errors
- 8000-8999: Formula Engine Errors
- 9000-9999: Copilot / AI Errors
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional


class ErrorSeverity(str, Enum):
    """Error severity levels."""
    ERROR = "ERROR"       # Hard error - operation cannot continue
    WARNING = "WARNING"   # Warning - operation continues but with caveats
    INFO = "INFO"         # Informational - no action required


class ErrorCategory(str, Enum):
    """Error categories for grouping and filtering."""
    AUTH = "AUTH"
    VALIDATION = "VALIDATION"
    UNDERWRITING = "UNDERWRITING"
    DATA = "DATA"
    INTEGRATION = "INTEGRATION"
    SYSTEM = "SYSTEM"
    BATCH = "BATCH"
    FORMULA = "FORMULA"
    COPILOT = "COPILOT"
    TENANT = "TENANT"
    CONFIG = "CONFIG"
    SECURITY = "SECURITY"


@dataclass(frozen=True)
class ErrorCode:
    """Immutable error code definition."""
    error_number: int
    code: str
    category: ErrorCategory
    severity: ErrorSeverity
    description: str
    resolution_hint: Optional[str] = None


# ─── Authentication & Authorization (1000-1999) ──────────────────────────────
AUTH_INVALID_CREDENTIALS = ErrorCode(
    error_number=1001,
    code="AUTH_INVALID_CREDENTIALS",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="Invalid username or password",
    resolution_hint="Verify credentials. Check caps lock. Use 'Forgot Password' if needed."
)

AUTH_ACCOUNT_LOCKED = ErrorCode(
    error_number=1002,
    code="AUTH_ACCOUNT_LOCKED",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="Account temporarily locked due to too many failed login attempts",
    resolution_hint="Wait for lockout to expire or contact admin to unlock."
)

AUTH_MFA_REQUIRED = ErrorCode(
    error_number=1003,
    code="AUTH_MFA_REQUIRED",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="Multi-factor authentication required for this role",
    resolution_hint="Enter TOTP code from authenticator app."
)

AUTH_MFA_INVALID = ErrorCode(
    error_number=1004,
    code="AUTH_MFA_INVALID",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="Invalid or expired MFA code",
    resolution_hint="Check time sync on device. Generate new code."
)

AUTH_TOKEN_EXPIRED = ErrorCode(
    error_number=1005,
    code="AUTH_TOKEN_EXPIRED",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="Authentication token has expired",
    resolution_hint="Log in again to obtain a new token."
)

AUTH_TOKEN_INVALID = ErrorCode(
    error_number=1006,
    code="AUTH_TOKEN_INVALID",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="Authentication token is invalid or malformed",
    resolution_hint="Log in again. Check token format in Authorization header."
)

AUTH_INSUFFICIENT_PERMISSIONS = ErrorCode(
    error_number=1007,
    code="AUTH_INSUFFICIENT_PERMISSIONS",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="Insufficient permissions for this operation",
    resolution_hint="Contact admin to grant required role/permission."
)

AUTH_TENANT_MISMATCH = ErrorCode(
    error_number=1008,
    code="AUTH_TENANT_MISMATCH",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="User does not belong to the requested tenant",
    resolution_hint="Verify tenant context. Contact admin for tenant assignment."
)

AUTH_USER_INACTIVE = ErrorCode(
    error_number=1009,
    code="AUTH_USER_INACTIVE",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="User account is inactive",
    resolution_hint="Contact admin to reactivate account."
)

AUTH_PASSWORD_EXPIRED = ErrorCode(
    error_number=1010,
    code="AUTH_PASSWORD_EXPIRED",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.WARNING,
    description="Password has expired and must be changed",
    resolution_hint="Use password change endpoint to set new password."
)

AUTH_API_KEY_INVALID = ErrorCode(
    error_number=1011,
    code="AUTH_API_KEY_INVALID",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.ERROR,
    description="Invalid or revoked API key",
    resolution_hint="Generate new API key or verify key permissions."
)

AUTH_RATE_LIMITED = ErrorCode(
    error_number=1012,
    code="AUTH_RATE_LIMITED",
    category=ErrorCategory.AUTH,
    severity=ErrorSeverity.WARNING,
    description="Too many requests from this client",
    resolution_hint="Reduce request frequency. Check rate limit headers."
)

# ─── Validation & Input Errors (2000-2999) ──────────────────────────────────
VALIDATION_MISSING_FIELD = ErrorCode(
    error_number=2001,
    code="VALIDATION_MISSING_FIELD",
    category=ErrorCategory.VALIDATION,
    severity=ErrorSeverity.ERROR,
    description="Required field is missing from request",
    resolution_hint="Check API documentation for required fields."
)

VALIDATION_INVALID_FORMAT = ErrorCode(
    error_number=2002,
    code="VALIDATION_INVALID_FORMAT",
    category=ErrorCategory.VALIDATION,
    severity=ErrorSeverity.ERROR,
    description="Field value does not match expected format",
    resolution_hint="Verify field format (email, date, UUID, etc.)."
)

VALIDATION_OUT_OF_RANGE = ErrorCode(
    error_number=2003,
    code="VALIDATION_OUT_OF_RANGE",
    category=ErrorCategory.VALIDATION,
    severity=ErrorSeverity.ERROR,
    description="Field value is outside allowed range",
    resolution_hint="Check minimum/maximum allowed values for this field."
)

VALIDATION_INVALID_ENUM = ErrorCode(
    error_number=2004,
    code="VALIDATION_INVALID_ENUM",
    category=ErrorCategory.VALIDATION,
    severity=ErrorSeverity.ERROR,
    description="Field value is not a valid option",
    resolution_hint="Use one of the allowed values listed in API documentation."
)

VALIDATION_DUPLICATE_VALUE = ErrorCode(
    error_number=2005,
    code="VALIDATION_DUPLICATE_VALUE",
    category=ErrorCategory.VALIDATION,
    severity=ErrorSeverity.ERROR,
    description="Value already exists (unique constraint violation)",
    resolution_hint="Use a different value or update existing record."
)

VALIDATION_CROSS_FIELD = ErrorCode(
    error_number=2006,
    code="VALIDATION_CROSS_FIELD",
    category=ErrorCategory.VALIDATION,
    severity=ErrorSeverity.ERROR,
    description="Field values are inconsistent with each other",
    resolution_hint="Verify related fields (e.g., benefit_term <= coverage_term)."
)

VALIDATION_PAYLOAD_TOO_LARGE = ErrorCode(
    error_number=2007,
    code="VALIDATION_PAYLOAD_TOO_LARGE",
    category=ErrorCategory.VALIDATION,
    severity=ErrorSeverity.ERROR,
    description="Request payload exceeds maximum allowed size",
    resolution_hint="Reduce request size or use batch/chunked upload."
)

VALIDATION_INVALID_JSON = ErrorCode(
    error_number=2008,
    code="VALIDATION_INVALID_JSON",
    category=ErrorCategory.VALIDATION,
    severity=ErrorSeverity.ERROR,
    description="Request body is not valid JSON",
    resolution_hint="Check JSON syntax. Ensure Content-Type is application/json."
)

# ─── Underwriting / Business Logic (3000-3999) ──────────────────────────────
UW_RULE_HARD_STOP = ErrorCode(
    error_number=3001,
    code="UW_RULE_HARD_STOP",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Underwriting rule triggered hard stop - case referred/declined",
    resolution_hint="Review triggered rules. Override requires authorized underwriter."
)

UW_RULE_SOFT_STOP = ErrorCode(
    error_number=3002,
    code="UW_RULE_SOFT_STOP",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.WARNING,
    description="Underwriting rule triggered soft stop - case requires review",
    resolution_hint="Review triggered rules. Case can proceed with underwriter approval."
)

UW_FCL_EXCEEDED = ErrorCode(
    error_number=3003,
    code="UW_FCL_EXCEEDED",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Free Cover Limit exceeded for this case",
    resolution_hint="Reduce sum assured or obtain reinsurance."
)

UW_NML_EXCEEDED = ErrorCode(
    error_number=3004,
    code="UW_NML_EXCEEDED",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Non-Medical Limit exceeded - medical requirements mandatory",
    resolution_hint="Submit required medical reports before proceeding."
)

UW_SAR_EXCEEDED = ErrorCode(
    error_number=3005,
    code="UW_SAR_EXCEEDED",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Sum at Risk exceeds authority limit",
    resolution_hint="Refer to senior underwriter or obtain reinsurance."
)

UW_AGE_OUT_OF_RANGE = ErrorCode(
    error_number=3006,
    code="UW_AGE_OUT_OF_RANGE",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Applicant age outside product allowed range",
    resolution_hint="Select appropriate product for applicant's age."
)

UW_FACE_AMOUNT_OUT_OF_RANGE = ErrorCode(
    error_number=3007,
    code="UW_FACE_AMOUNT_OUT_OF_RANGE",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Face amount outside product allowed range",
    resolution_hint="Adjust face amount to within product min/max limits."
)

UW_TERM_OUT_OF_RANGE = ErrorCode(
    error_number=3008,
    code="UW_TERM_OUT_OF_RANGE",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Policy term outside product allowed range",
    resolution_hint="Select term from product's allowed terms list."
)

UW_PREM_TERM_EXCEEDS_BENEFIT = ErrorCode(
    error_number=3009,
    code="UW_PREM_TERM_EXCEEDS_BENEFIT",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Premium term cannot exceed benefit term",
    resolution_hint="Set premium_term_yrs <= benefit_term_yrs."
)

UW_PRODUCT_NOT_FOUND = ErrorCode(
    error_number=3010,
    code="UW_PRODUCT_NOT_FOUND",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Product code not found or not active for tenant",
    resolution_hint="Verify product code. Check tenant product configuration."
)

UW_PRODUCT_INACTIVE = ErrorCode(
    error_number=3011,
    code="UW_PRODUCT_INACTIVE",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Product is not active for new business",
    resolution_hint="Contact admin to activate product or select different product."
)

UW_CASE_NOT_FOUND = ErrorCode(
    error_number=3012,
    code="UW_CASE_NOT_FOUND",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Underwriting case not found",
    resolution_hint="Verify case ID. Check tenant context."
)

UW_DECISION_NOT_FOUND = ErrorCode(
    error_number=3013,
    code="UW_DECISION_NOT_FOUND",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Underwriting decision not found for case",
    resolution_hint="Case may not have been evaluated yet."
)

UW_OVERRIDE_NOT_AUTHORIZED = ErrorCode(
    error_number=3014,
    code="UW_OVERRIDE_NOT_AUTHORIZED",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="User not authorized to override underwriting decision",
    resolution_hint="Requires senior_underwriter or admin role."
)

UW_OVERRIDE_REASON_REQUIRED = ErrorCode(
    error_number=3015,
    code="UW_OVERRIDE_REASON_REQUIRED",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.ERROR,
    description="Override reason is mandatory for manual overrides",
    resolution_hint="Provide detailed justification for override."
)

UW_REQUIREMENTS_OUTSTANDING = ErrorCode(
    error_number=3016,
    code="UW_REQUIREMENTS_OUTSTANDING",
    category=ErrorCategory.UNDERWRITING,
    severity=ErrorSeverity.WARNING,
    description="Outstanding requirements must be fulfilled before decision",
    resolution_hint="Submit pending requirements or request postponement."
)

# ─── Data & Database Errors (4000-4999) ─────────────────────────────────────
DB_CONNECTION_FAILED = ErrorCode(
    error_number=4001,
    code="DB_CONNECTION_FAILED",
    category=ErrorCategory.DATA,
    severity=ErrorSeverity.ERROR,
    description="Database connection failed",
    resolution_hint="Check database availability. Contact infrastructure team."
)

DB_QUERY_TIMEOUT = ErrorCode(
    error_number=4002,
    code="DB_QUERY_TIMEOUT",
    category=ErrorCategory.DATA,
    severity=ErrorSeverity.ERROR,
    description="Database query timed out",
    resolution_hint="Optimize query or increase timeout. Check for locks."
)

DB_DEADLOCK = ErrorCode(
    error_number=4003,
    code="DB_DEADLOCK",
    category=ErrorCategory.DATA,
    severity=ErrorSeverity.ERROR,
    description="Database deadlock detected",
    resolution_hint="Retry operation. Check for long-running transactions."
)

DB_CONSTRAINT_VIOLATION = ErrorCode(
    error_number=4004,
    code="DB_CONSTRAINT_VIOLATION",
    category=ErrorCategory.DATA,
    severity=ErrorSeverity.ERROR,
    description="Database constraint violation (FK, UK, CHECK)",
    resolution_hint="Verify referential integrity. Check unique constraints."
)

DB_RECORD_NOT_FOUND = ErrorCode(
    error_number=4005,
    code="DB_RECORD_NOT_FOUND",
    category=ErrorCategory.DATA,
    severity=ErrorSeverity.ERROR,
    description="Requested record does not exist",
    resolution_hint="Verify ID. Check if record was deleted."
)

DB_CONCURRENT_MODIFICATION = ErrorCode(
    error_number=4006,
    code="DB_CONCURRENT_MODIFICATION",
    category=ErrorCategory.DATA,
    severity=ErrorSeverity.ERROR,
    description="Record was modified by another transaction",
    resolution_hint="Refresh data and retry. Optimistic locking conflict."
)

DB_MIGRATION_PENDING = ErrorCode(
    error_number=4007,
    code="DB_MIGRATION_PENDING",
    category=ErrorCategory.DATA,
    severity=ErrorSeverity.WARNING,
    description="Database has pending migrations",
    resolution_hint="Run migrations before deploying new version."
)

DB_SCHEMA_DRIFT = ErrorCode(
    error_number=4008,
    code="DB_SCHEMA_DRIFT",
    category=ErrorCategory.DATA,
    severity=ErrorSeverity.WARNING,
    description="Database schema differs from migration baseline",
    resolution_hint="Run drift audit. Apply missing migrations."
)

# ─── External Integration Errors (5000-5999) ────────────────────────────────
INT_SMTP_CONNECTION_FAILED = ErrorCode(
    error_number=5001,
    code="INT_SMTP_CONNECTION_FAILED",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.ERROR,
    description="Failed to connect to SMTP server",
    resolution_hint="Verify SMTP host/port. Check network/firewall."
)

INT_SMTP_AUTH_FAILED = ErrorCode(
    error_number=5002,
    code="INT_SMTP_AUTH_FAILED",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.ERROR,
    description="SMTP authentication failed",
    resolution_hint="Verify SMTP username/password. Use app password for Gmail."
)

INT_SMTP_SEND_FAILED = ErrorCode(
    error_number=5003,
    code="INT_SMTP_SEND_FAILED",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.ERROR,
    description="Failed to send email via SMTP",
    resolution_hint="Check recipient address. Check SMTP server logs."
)

INT_VAULT_UNSEALED = ErrorCode(
    error_number=5004,
    code="INT_VAULT_UNSEALED",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.ERROR,
    description="HashiCorp Vault is sealed",
    resolution_hint="Unseal Vault using unseal keys."
)

INT_VAULT_AUTH_FAILED = ErrorCode(
    error_number=5005,
    code="INT_VAULT_AUTH_FAILED",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.ERROR,
    description="Failed to authenticate with Vault",
    resolution_hint="Verify Vault token/role_id. Check Vault policies."
)

INT_VAULT_SECRET_NOT_FOUND = ErrorCode(
    error_number=5006,
    code="INT_VAULT_SECRET_NOT_FOUND",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.ERROR,
    description="Requested secret not found in Vault",
    resolution_hint="Verify secret path. Check KV mount and prefix."
)

INT_OLLAMA_UNAVAILABLE = ErrorCode(
    error_number=5007,
    code="INT_OLLAMA_UNAVAILABLE",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.WARNING,
    description="Ollama LLM service unavailable - using fallback",
    resolution_hint="Check Ollama container. Verify GPU allocation."
)

INT_OLLAMA_TIMEOUT = ErrorCode(
    error_number=5008,
    code="INT_OLLAMA_TIMEOUT",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.WARNING,
    description="Ollama request timed out - using fallback",
    resolution_hint="Check Ollama load. Consider increasing timeout."
)

INT_OLLAMA_MODEL_NOT_FOUND = ErrorCode(
    error_number=5009,
    code="INT_OLLAMA_MODEL_NOT_FOUND",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.ERROR,
    description="Requested Ollama model not available",
    resolution_hint="Pull model (ollama pull). Verify model name."
)

INT_REINSURER_API_FAILED = ErrorCode(
    error_number=5010,
    code="INT_REINSURER_API_FAILED",
    category=ErrorCategory.INTEGRATION,
    severity=ErrorSeverity.ERROR,
    description="Reinsurer API call failed",
    resolution_hint="Check reinsurer endpoint. Verify API credentials."
)

# ─── System / Infrastructure Errors (6000-6999) ─────────────────────────────
SYS_CONFIG_MISSING = ErrorCode(
    error_number=6001,
    code="SYS_CONFIG_MISSING",
    category=ErrorCategory.SYSTEM,
    severity=ErrorSeverity.ERROR,
    description="Required system configuration is missing",
    resolution_hint="Configure missing setting in system_config table."
)

SYS_FILE_NOT_FOUND = ErrorCode(
    error_number=6002,
    code="SYS_FILE_NOT_FOUND",
    category=ErrorCategory.SYSTEM,
    severity=ErrorSeverity.ERROR,
    description="Required file not found",
    resolution_hint="Verify file path. Check deployment artifacts."
)

SYS_DISK_FULL = ErrorCode(
    error_number=6003,
    code="SYS_DISK_FULL",
    category=ErrorCategory.SYSTEM,
    severity=ErrorSeverity.ERROR,
    description="Disk space exhausted",
    resolution_hint="Free disk space. Check log rotation and retention."
)

SYS_MEMORY_EXHAUSTED = ErrorCode(
    error_number=6004,
    code="SYS_MEMORY_EXHAUSTED",
    category=ErrorCategory.SYSTEM,
    severity=ErrorSeverity.ERROR,
    description="System memory exhausted",
    resolution_hint="Check for memory leaks. Increase container memory limit."
)

SYS_SERVICE_UNAVAILABLE = ErrorCode(
    error_number=6005,
    code="SYS_SERVICE_UNAVAILABLE",
    category=ErrorCategory.SYSTEM,
    severity=ErrorSeverity.ERROR,
    description="Internal service unavailable",
    resolution_hint="Check dependent service health. Review circuit breakers."
)

SYS_UNHANDLED_EXCEPTION = ErrorCode(
    error_number=6006,
    code="SYS_UNHANDLED_EXCEPTION",
    category=ErrorCategory.SYSTEM,
    severity=ErrorSeverity.ERROR,
    description="Unexpected internal error occurred",
    resolution_hint="Check application logs. Contact development team."
)

# ─── Batch Processing Errors (7000-7999) ────────────────────────────────────
BATCH_FILE_EMPTY = ErrorCode(
    error_number=7001,
    code="BATCH_FILE_EMPTY",
    category=ErrorCategory.BATCH,
    severity=ErrorSeverity.ERROR,
    description="Uploaded batch file is empty",
    resolution_hint="Upload file with data rows."
)

BATCH_FILE_FORMAT_INVALID = ErrorCode(
    error_number=7002,
    code="BATCH_FILE_FORMAT_INVALID",
    category=ErrorCategory.BATCH,
    severity=ErrorSeverity.ERROR,
    description="Batch file format not recognized (expected CSV/Excel)",
    resolution_hint="Save as CSV or Excel (.xlsx). Check encoding."
)

BATCH_MISSING_REQUIRED_COLUMNS = ErrorCode(
    error_number=7003,
    code="BATCH_MISSING_REQUIRED_COLUMNS",
    category=ErrorCategory.BATCH,
    severity=ErrorSeverity.ERROR,
    description="Batch file missing required columns",
    resolution_hint="Include all mandatory columns per template."
)

BATCH_ROW_VALIDATION_FAILED = ErrorCode(
    error_number=7004,
    code="BATCH_ROW_VALIDATION_FAILED",
    category=ErrorCategory.BATCH,
    severity=ErrorSeverity.WARNING,
    description="One or more batch rows failed validation",
    resolution_hint="Review error report. Fix data and re-upload."
)

BATCH_DUPLICATE_APPLICANT = ErrorCode(
    error_number=7005,
    code="BATCH_DUPLICATE_APPLICANT",
    category=ErrorCategory.BATCH,
    severity=ErrorSeverity.WARNING,
    description="Duplicate applicant reference in batch",
    resolution_hint="Remove duplicates or use unique applicant_ref."
)

BATCH_PROCESSING_FAILED = ErrorCode(
    error_number=7006,
    code="BATCH_PROCESSING_FAILED",
    category=ErrorCategory.BATCH,
    severity=ErrorSeverity.ERROR,
    description="Batch processing encountered fatal error",
    resolution_hint="Check batch job logs. Resolve errors and retry."
)

BATCH_JOB_NOT_FOUND = ErrorCode(
    error_number=7007,
    code="BATCH_JOB_NOT_FOUND",
    category=ErrorCategory.BATCH,
    severity=ErrorSeverity.ERROR,
    description="Batch job ID not found",
    resolution_hint="Verify job ID. Check job status."
)

# ─── Formula Engine Errors (8000-8999) ──────────────────────────────────────
FORMULA_NOT_FOUND = ErrorCode(
    error_number=8001,
    code="FORMULA_NOT_FOUND",
    category=ErrorCategory.FORMULA,
    severity=ErrorSeverity.ERROR,
    description="No formula configured for product/formula_type",
    resolution_hint="Configure formula in uw_formula table for this product."
)

FORMULA_STEP_INVALID = ErrorCode(
    error_number=8002,
    code="FORMULA_STEP_INVALID",
    category=ErrorCategory.FORMULA,
    severity=ErrorSeverity.ERROR,
    description="Formula step configuration invalid",
    resolution_hint="Check step operator, parameter, operand values."
)

FORMULA_USER_LABEL_MISSING = ErrorCode(
    error_number=8003,
    code="FORMULA_USER_LABEL_MISSING",
    category=ErrorCategory.FORMULA,
    severity=ErrorSeverity.ERROR,
    description="Formula references user_label not provided in request",
    resolution_hint="Include required user_label in evaluate payload."
)

FORMULA_REF_TABLE_MISSING = ErrorCode(
    error_number=8004,
    code="FORMULA_REF_TABLE_MISSING",
    category=ErrorCategory.FORMULA,
    severity=ErrorSeverity.ERROR,
    description="Formula references reference_table with no matching row",
    resolution_hint="Populate uw_reference_table_row for this table/key."
)

FORMULA_DIVISION_BY_ZERO = ErrorCode(
    error_number=8005,
    code="FORMULA_DIVISION_BY_ZERO",
    category=ErrorCategory.FORMULA,
    severity=ErrorSeverity.ERROR,
    description="Formula execution attempted division by zero",
    resolution_hint="Add IF condition to handle zero denominator."
)

FORMULA_INFINITE_LOOP = ErrorCode(
    error_number=8006,
    code="FORMULA_INFINITE_LOOP",
    category=ErrorCategory.FORMULA,
    severity=ErrorSeverity.ERROR,
    description="Formula execution detected infinite loop (GOTO cycle)",
    resolution_hint="Review GOTO/IF/ELSE logic. Ensure loop termination."
)

FORMULA_MAX_ITERS_EXCEEDED = ErrorCode(
    error_number=8007,
    code="FORMULA_MAX_ITERS_EXCEEDED",
    category=ErrorCategory.FORMULA,
    severity=ErrorSeverity.ERROR,
    description="Formula exceeded maximum step iterations",
    resolution_hint="Simplify formula. Check for recursive GOTO."
)

FORMULA_PREM_CALC_FAILED = ErrorCode(
    error_number=8008,
    code="FORMULA_PREM_CALC_FAILED",
    category=ErrorCategory.FORMULA,
    severity=ErrorSeverity.ERROR,
    description="Premium formula execution failed",
    resolution_hint="Check formula steps. Verify all context variables."
)

FORMULA_BENEFIT_CALC_FAILED = ErrorCode(
    error_number=8009,
    code="FORMULA_BENEFIT_CALC_FAILED",
    category=ErrorCategory.FORMULA,
    severity=ErrorSeverity.ERROR,
    description="Benefit formula execution failed",
    resolution_hint="Check benefit formula configuration for product."
)

# ─── Copilot / AI Errors (9000-9999) ────────────────────────────────────────
COPILOT_CONTEXT_BUILD_FAILED = ErrorCode(
    error_number=9001,
    code="COPILOT_CONTEXT_BUILD_FAILED",
    category=ErrorCategory.COPILOT,
    severity=ErrorSeverity.ERROR,
    description="Failed to build case context for Copilot",
    resolution_hint="Verify case exists. Check database connectivity."
)

COPILOT_LLM_UNAVAILABLE = ErrorCode(
    error_number=9002,
    code="COPILOT_LLM_UNAVAILABLE",
    category=ErrorCategory.COPILOT,
    severity=ErrorSeverity.WARNING,
    description="LLM service unavailable - using deterministic fallback",
    resolution_hint="Check Ollama service. Fallback template used."
)

COPILOT_OUTPUT_VALID_FAILED = ErrorCode(
    error_number=9003,
    code="COPILOT_OUTPUT_VALID_FAILED",
    category=ErrorCategory.COPILOT,
    severity=ErrorSeverity.WARNING,
    description="LLM output failed validation - using fallback",
    resolution_hint="Check prompt template. Review validation rules."
)

COPILOT_RAG_NO_RESULTS = ErrorCode(
    error_number=9004,
    code="COPILOT_RAG_NO_RESULTS",
    category=ErrorCategory.COPILOT,
    severity=ErrorSeverity.INFO,
    description="No guideline passages found for query",
    resolution_hint="Ingest guidelines for this product/reinsurer."
)

COPILOT_CASE_NOT_FOUND = ErrorCode(
    error_number=9005,
    code="COPILOT_CASE_NOT_FOUND",
    category=ErrorCategory.COPILOT,
    severity=ErrorSeverity.ERROR,
    description="Case not found for Copilot request",
    resolution_hint="Verify case_id and tenant context."
)

COPILOT_FEATURE_DISABLED = ErrorCode(
    error_number=9006,
    code="COPILOT_FEATURE_DISABLED",
    category=ErrorCategory.COPILOT,
    severity=ErrorSeverity.INFO,
    description="Copilot feature flag is disabled",
    resolution_hint="Enable feature flag in system config."
)

# ─── Tenant Errors (10000-10999) ────────────────────────────────────────────
TENANT_NOT_FOUND = ErrorCode(
    error_number=10001,
    code="TENANT_NOT_FOUND",
    category=ErrorCategory.TENANT,
    severity=ErrorSeverity.ERROR,
    description="Tenant not found",
    resolution_hint="Verify tenant_id. Check tenant configuration."
)

TENANT_INACTIVE = ErrorCode(
    error_number=10002,
    code="TENANT_INACTIVE",
    category=ErrorCategory.TENANT,
    severity=ErrorSeverity.ERROR,
    description="Tenant is inactive",
    resolution_hint="Contact platform admin to activate tenant."
)

TENANT_QUOTA_EXCEEDED = ErrorCode(
    error_number=10003,
    code="TENANT_QUOTA_EXCEEDED",
    category=ErrorCategory.TENANT,
    severity=ErrorSeverity.WARNING,
    description="Tenant quota exceeded (cases, API calls, storage)",
    resolution_hint="Upgrade plan or request quota increase."
)

# ─── Configuration Errors (11000-11999) ─────────────────────────────────────
CONFIG_MISSING_REQUIRED = ErrorCode(
    error_number=11001,
    code="CONFIG_MISSING_REQUIRED",
    category=ErrorCategory.CONFIG,
    severity=ErrorSeverity.ERROR,
    description="Required configuration setting is missing",
    resolution_hint="Add missing config in system_config table."
)

CONFIG_INVALID_VALUE = ErrorCode(
    error_number=11002,
    code="CONFIG_INVALID_VALUE",
    category=ErrorCategory.CONFIG,
    severity=ErrorSeverity.ERROR,
    description="Configuration value is invalid",
    resolution_hint="Verify config format and allowed values."
)

# ─── Security Errors (12000-12999) ──────────────────────────────────────────
SEC_CSRF_FAILED = ErrorCode(
    error_number=12001,
    code="SEC_CSRF_FAILED",
    category=ErrorCategory.SECURITY,
    severity=ErrorSeverity.ERROR,
    description="CSRF token validation failed",
    resolution_hint="Include valid CSRF token in request header."
)

SEC_XSS_DETECTED = ErrorCode(
    error_number=12002,
    code="SEC_XSS_DETECTED",
    category=ErrorCategory.SECURITY,
    severity=ErrorSeverity.ERROR,
    description="Potential XSS payload detected in input",
    resolution_hint="Sanitize input. Do not include script tags."
)

SEC_SQL_INJECTION_DETECTED = ErrorCode(
    error_number=12003,
    code="SEC_SQL_INJECTION_DETECTED",
    category=ErrorCategory.SECURITY,
    severity=ErrorSeverity.ERROR,
    description="Potential SQL injection detected in input",
    resolution_hint="Use parameterized queries. Validate input."
)

SEC_PATH_TRAVERSAL_DETECTED = ErrorCode(
    error_number=12004,
    code="SEC_PATH_TRAVERSAL_DETECTED",
    category=ErrorCategory.SECURITY,
    severity=ErrorSeverity.ERROR,
    description="Path traversal attempt detected",
    resolution_hint="Use safe file APIs. Validate file paths."
)

# ─── Registry ────────────────────────────────────────────────────────────────
_ALL_CODES = [
    # Auth
    AUTH_INVALID_CREDENTIALS, AUTH_ACCOUNT_LOCKED, AUTH_MFA_REQUIRED,
    AUTH_MFA_INVALID, AUTH_TOKEN_EXPIRED, AUTH_TOKEN_INVALID,
    AUTH_INSUFFICIENT_PERMISSIONS, AUTH_TENANT_MISMATCH, AUTH_USER_INACTIVE,
    AUTH_PASSWORD_EXPIRED, AUTH_API_KEY_INVALID, AUTH_RATE_LIMITED,
    # Validation
    VALIDATION_MISSING_FIELD, VALIDATION_INVALID_FORMAT, VALIDATION_OUT_OF_RANGE,
    VALIDATION_INVALID_ENUM, VALIDATION_DUPLICATE_VALUE, VALIDATION_CROSS_FIELD,
    VALIDATION_PAYLOAD_TOO_LARGE, VALIDATION_INVALID_JSON,
    # Underwriting
    UW_RULE_HARD_STOP, UW_RULE_SOFT_STOP, UW_FCL_EXCEEDED, UW_NML_EXCEEDED,
    UW_SAR_EXCEEDED, UW_AGE_OUT_OF_RANGE, UW_FACE_AMOUNT_OUT_OF_RANGE,
    UW_TERM_OUT_OF_RANGE, UW_PREM_TERM_EXCEEDS_BENEFIT,
    UW_PRODUCT_NOT_FOUND, UW_PRODUCT_INACTIVE, UW_CASE_NOT_FOUND,
    UW_DECISION_NOT_FOUND, UW_OVERRIDE_NOT_AUTHORIZED, UW_OVERRIDE_REASON_REQUIRED,
    UW_REQUIREMENTS_OUTSTANDING,
    # Data
    DB_CONNECTION_FAILED, DB_QUERY_TIMEOUT, DB_DEADLOCK,
    DB_CONSTRAINT_VIOLATION, DB_RECORD_NOT_FOUND, DB_CONCURRENT_MODIFICATION,
    DB_MIGRATION_PENDING, DB_SCHEMA_DRIFT,
    # Integration
    INT_SMTP_CONNECTION_FAILED, INT_SMTP_AUTH_FAILED, INT_SMTP_SEND_FAILED,
    INT_VAULT_UNSEALED, INT_VAULT_AUTH_FAILED, INT_VAULT_SECRET_NOT_FOUND,
    INT_OLLAMA_UNAVAILABLE, INT_OLLAMA_TIMEOUT, INT_OLLAMA_MODEL_NOT_FOUND,
    INT_REINSURER_API_FAILED,
    # System
    SYS_CONFIG_MISSING, SYS_FILE_NOT_FOUND, SYS_DISK_FULL,
    SYS_MEMORY_EXHAUSTED, SYS_SERVICE_UNAVAILABLE, SYS_UNHANDLED_EXCEPTION,
    # Batch
    BATCH_FILE_EMPTY, BATCH_FILE_FORMAT_INVALID, BATCH_MISSING_REQUIRED_COLUMNS,
    BATCH_ROW_VALIDATION_FAILED, BATCH_DUPLICATE_APPLICANT,
    BATCH_PROCESSING_FAILED, BATCH_JOB_NOT_FOUND,
    # Formula
    FORMULA_NOT_FOUND, FORMULA_STEP_INVALID, FORMULA_USER_LABEL_MISSING,
    FORMULA_REF_TABLE_MISSING, FORMULA_DIVISION_BY_ZERO,
    FORMULA_INFINITE_LOOP, FORMULA_MAX_ITERS_EXCEEDED,
    FORMULA_PREM_CALC_FAILED, FORMULA_BENEFIT_CALC_FAILED,
    # Copilot
    COPILOT_CONTEXT_BUILD_FAILED, COPILOT_LLM_UNAVAILABLE,
    COPILOT_OUTPUT_VALID_FAILED, COPILOT_RAG_NO_RESULTS,
    COPILOT_CASE_NOT_FOUND, COPILOT_FEATURE_DISABLED,
    # Tenant
    TENANT_NOT_FOUND, TENANT_INACTIVE, TENANT_QUOTA_EXCEEDED,
    # Config
    CONFIG_MISSING_REQUIRED, CONFIG_INVALID_VALUE,
    # Security
    SEC_CSRF_FAILED, SEC_XSS_DETECTED, SEC_SQL_INJECTION_DETECTED,
    SEC_PATH_TRAVERSAL_DETECTED,
]


def get_all_codes() -> list[ErrorCode]:
    """Get all defined error codes."""
    return _ALL_CODES.copy()


def get_code(error_number: int) -> Optional[ErrorCode]:
    """Get error code by error_number."""
    for code in _ALL_CODES:
        if code.error_number == error_number:
            return code
    return None


def get_by_code_str(code_str: str) -> Optional[ErrorCode]:
    """Get error code by code string (e.g., 'AUTH_INVALID_CREDENTIALS')."""
    for code in _ALL_CODES:
        if code.code == code_str:
            return code
    return None


def get_by_category(category: ErrorCategory) -> list[ErrorCode]:
    """Get all error codes for a category."""
    return [c for c in _ALL_CODES if c.category == category]


def get_by_severity(severity: ErrorSeverity) -> list[ErrorCode]:
    """Get all error codes for a severity."""
    return [c for c in _ALL_CODES if c.severity == severity]


def seed_error_codes_sql() -> str:
    """Generate SQL to seed error_codes table."""
    lines = ["INSERT INTO error_codes (error_number, error_code, category, severity, description, resolution_hint, is_active) VALUES"]
    for i, ec in enumerate(_ALL_CODES):
        comma = "," if i < len(_ALL_CODES) - 1 else ";"
        resolution = ec.resolution_hint.replace("'", "''") if ec.resolution_hint else "NULL"
        desc = ec.description.replace("'", "''")
        lines.append(
            f"  ({ec.error_number}, '{ec.code}', '{ec.category.value}', "
            f"'{ec.severity.value}', '{desc}', '{resolution}', true){comma}"
        )
    return "\n".join(lines)