-- V092: Seed error_codes table with comprehensive system error codes
-- Error Number Ranges:
-- 1000-1999: Authentication & Authorization
-- 2000-2999: Validation & Input Errors
-- 3000-3999: Business Logic / Underwriting Rules
-- 4000-4999: Data & Database Errors
-- 5000-5999: External Integration / Notification Errors
-- 6000-6999: System / Infrastructure Errors
-- 7000-7999: Batch Processing Errors
-- 8000-8999: Formula Engine Errors
-- 9000-9999: Copilot / AI Errors
-- 10000-10999: Tenant Errors
-- 11000-11999: Configuration Errors
-- 12000-12999: Security Errors

INSERT INTO error_codes (error_number, error_code, category, severity, description, resolution_hint, is_active) VALUES
  (1001, 'AUTH_INVALID_CREDENTIALS', 'AUTH', 'ERROR', 'Invalid username or password', 'Verify credentials. Check caps lock. Use ''Forgot Password'' if needed.', true),
  (1002, 'AUTH_ACCOUNT_LOCKED', 'AUTH', 'ERROR', 'Account temporarily locked due to too many failed login attempts', 'Wait for lockout to expire or contact admin to unlock.', true),
  (1003, 'AUTH_MFA_REQUIRED', 'AUTH', 'ERROR', 'Multi-factor authentication required for this role', 'Enter TOTP code from authenticator app.', true),
  (1004, 'AUTH_MFA_INVALID', 'AUTH', 'ERROR', 'Invalid or expired MFA code', 'Check time sync on device. Generate new code.', true),
  (1005, 'AUTH_TOKEN_EXPIRED', 'AUTH', 'ERROR', 'Authentication token has expired', 'Log in again to obtain a new token.', true),
  (1006, 'AUTH_TOKEN_INVALID', 'AUTH', 'ERROR', 'Authentication token is invalid or malformed', 'Log in again. Check token format in Authorization header.', true),
  (1007, 'AUTH_INSUFFICIENT_PERMISSIONS', 'AUTH', 'ERROR', 'Insufficient permissions for this operation', 'Contact admin to grant required role/permission.', true),
  (1008, 'AUTH_TENANT_MISMATCH', 'AUTH', 'ERROR', 'User does not belong to the requested tenant', 'Verify tenant context. Contact admin for tenant assignment.', true),
  (1009, 'AUTH_USER_INACTIVE', 'AUTH', 'ERROR', 'User account is inactive', 'Contact admin to reactivate account.', true),
  (1010, 'AUTH_PASSWORD_EXPIRED', 'AUTH', 'WARNING', 'Password has expired and must be changed', 'Use password change endpoint to set new password.', true),
  (1011, 'AUTH_API_KEY_INVALID', 'AUTH', 'ERROR', 'Invalid or revoked API key', 'Generate new API key or verify key permissions.', true),
  (1012, 'AUTH_RATE_LIMITED', 'AUTH', 'WARNING', 'Too many requests from this client', 'Reduce request frequency. Check rate limit headers.', true),
  -- Validation & Input Errors (2000-2999)
  (2001, 'VALIDATION_MISSING_FIELD', 'VALIDATION', 'ERROR', 'Required field is missing from request', 'Check API documentation for required fields.', true),
  (2002, 'VALIDATION_INVALID_FORMAT', 'VALIDATION', 'ERROR', 'Field value does not match expected format', 'Verify field format (email, date, UUID, etc.).', true),
  (2003, 'VALIDATION_OUT_OF_RANGE', 'VALIDATION', 'ERROR', 'Field value is outside allowed range', 'Check minimum/maximum allowed values for this field.', true),
  (2004, 'VALIDATION_INVALID_ENUM', 'VALIDATION', 'ERROR', 'Field value is not a valid option', 'Use one of the allowed values listed in API documentation.', true),
  (2005, 'VALIDATION_DUPLICATE_VALUE', 'VALIDATION', 'ERROR', 'Value already exists (unique constraint violation)', 'Use a different value or update existing record.', true),
  (2006, 'VALIDATION_CROSS_FIELD', 'VALIDATION', 'ERROR', 'Field values are inconsistent with each other', 'Verify related fields (e.g., benefit_term <= coverage_term).', true),
  (2007, 'VALIDATION_PAYLOAD_TOO_LARGE', 'VALIDATION', 'ERROR', 'Request payload exceeds maximum allowed size', 'Reduce request size or use batch/chunked upload.', true),
  (2008, 'VALIDATION_INVALID_JSON', 'VALIDATION', 'ERROR', 'Request body is not valid JSON', 'Check JSON syntax. Ensure Content-Type is application/json.', true),
  -- Underwriting / Business Logic (3000-3999)
  (3001, 'UW_RULE_HARD_STOP', 'UNDERWRITING', 'ERROR', 'Underwriting rule triggered hard stop - case referred/declined', 'Review triggered rules. Override requires authorized underwriter.', true),
  (3002, 'UW_RULE_SOFT_STOP', 'UNDERWRITING', 'WARNING', 'Underwriting rule triggered soft stop - case requires review', 'Review triggered rules. Case can proceed with underwriter approval.', true),
  (3003, 'UW_FCL_EXCEEDED', 'UNDERWRITING', 'ERROR', 'Free Cover Limit exceeded for this case', 'Reduce sum assured or obtain reinsurance.', true),
  (3004, 'UW_NML_EXCEEDED', 'UNDERWRITING', 'ERROR', 'Non-Medical Limit exceeded - medical requirements mandatory', 'Submit required medical reports before proceeding.', true),
  (3005, 'UW_SAR_EXCEEDED', 'UNDERWRITING', 'ERROR', 'Sum at Risk exceeds authority limit', 'Refer to senior underwriter or obtain reinsurance.', true),
  (3006, 'UW_AGE_OUT_OF_RANGE', 'UNDERWRITING', 'ERROR', 'Applicant age outside product allowed range', 'Select appropriate product for applicant''s age.', true),
  (3007, 'UW_FACE_AMOUNT_OUT_OF_RANGE', 'UNDERWRITING', 'ERROR', 'Face amount outside product allowed range', 'Adjust face amount to within product min/max limits.', true),
  (3008, 'UW_TERM_OUT_OF_RANGE', 'UNDERWRITING', 'ERROR', 'Policy term outside product allowed range', 'Select term from product''s allowed terms list.', true),
  (3009, 'UW_PREM_TERM_EXCEEDS_BENEFIT', 'UNDERWRITING', 'ERROR', 'Premium term cannot exceed benefit term', 'Set premium_term_yrs <= benefit_term_yrs.', true),
  (3010, 'UW_PRODUCT_NOT_FOUND', 'UNDERWRITING', 'ERROR', 'Product code not found or not active for tenant', 'Verify product code. Check tenant product configuration.', true),
  (3011, 'UW_PRODUCT_INACTIVE', 'UNDERWRITING', 'ERROR', 'Product is not active for new business', 'Contact admin to activate product or select different product.', true),
  (3012, 'UW_CASE_NOT_FOUND', 'UNDERWRITING', 'ERROR', 'Underwriting case not found', 'Verify case ID. Check tenant context.', true),
  (3013, 'UW_DECISION_NOT_FOUND', 'UNDERWRITING', 'ERROR', 'Underwriting decision not found for case', 'Case may not have been evaluated yet.', true),
  (3014, 'UW_OVERRIDE_NOT_AUTHORIZED', 'UNDERWRITING', 'ERROR', 'User not authorized to override underwriting decision', 'Requires senior_underwriter or admin role.', true),
  (3015, 'UW_OVERRIDE_REASON_REQUIRED', 'UNDERWRITING', 'ERROR', 'Override reason is mandatory for manual overrides', 'Provide detailed justification for override.', true),
  (3016, 'UW_REQUIREMENTS_OUTSTANDING', 'UNDERWRITING', 'WARNING', 'Outstanding requirements must be fulfilled before decision', 'Submit pending requirements or request postponement.', true),
  -- Data & Database Errors (4000-4999)
  (4001, 'DB_CONNECTION_FAILED', 'DATA', 'ERROR', 'Database connection failed', 'Check database availability. Contact infrastructure team.', true),
  (4002, 'DB_QUERY_TIMEOUT', 'DATA', 'ERROR', 'Database query timed out', 'Optimize query or increase timeout. Check for locks.', true),
  (4003, 'DB_DEADLOCK', 'DATA', 'ERROR', 'Database deadlock detected', 'Retry operation. Check for long-running transactions.', true),
  (4004, 'DB_CONSTRAINT_VIOLATION', 'DATA', 'ERROR', 'Database constraint violation (FK, UK, CHECK)', 'Verify referential integrity. Check unique constraints.', true),
  (4005, 'DB_RECORD_NOT_FOUND', 'DATA', 'ERROR', 'Requested record does not exist', 'Verify ID. Check if record was deleted.', true),
  (4006, 'DB_CONCURRENT_MODIFICATION', 'DATA', 'ERROR', 'Record was modified by another transaction', 'Refresh data and retry. Optimistic locking conflict.', true),
  (4007, 'DB_MIGRATION_PENDING', 'DATA', 'WARNING', 'Database has pending migrations', 'Run migrations before deploying new version.', true),
  (4008, 'DB_SCHEMA_DRIFT', 'DATA', 'WARNING', 'Database schema differs from migration baseline', 'Run drift audit. Apply missing migrations.', true),
  -- External Integration Errors (5000-5999)
  (5001, 'INT_SMTP_CONNECTION_FAILED', 'INTEGRATION', 'ERROR', 'Failed to connect to SMTP server', 'Verify SMTP host/port. Check network/firewall.', true),
  (5002, 'INT_SMTP_AUTH_FAILED', 'INTEGRATION', 'ERROR', 'SMTP authentication failed', 'Verify SMTP username/password. Use app password for Gmail.', true),
  (5003, 'INT_SMTP_SEND_FAILED', 'INTEGRATION', 'ERROR', 'Failed to send email via SMTP', 'Check recipient address. Check SMTP server logs.', true),
  (5004, 'INT_VAULT_UNSEALED', 'INTEGRATION', 'ERROR', 'HashiCorp Vault is sealed', 'Unseal Vault using unseal keys.', true),
  (5005, 'INT_VAULT_AUTH_FAILED', 'INTEGRATION', 'ERROR', 'Failed to authenticate with Vault', 'Verify Vault token/role_id. Check Vault policies.', true),
  (5006, 'INT_VAULT_SECRET_NOT_FOUND', 'INTEGRATION', 'ERROR', 'Requested secret not found in Vault', 'Verify secret path. Check KV mount and prefix.', true),
  (5007, 'INT_OLLAMA_UNAVAILABLE', 'INTEGRATION', 'WARNING', 'Ollama LLM service unavailable - using fallback', 'Check Ollama container. Verify GPU allocation.', true),
  (5008, 'INT_OLLAMA_TIMEOUT', 'INTEGRATION', 'WARNING', 'Ollama request timed out - using fallback', 'Check Ollama load. Consider increasing timeout.', true),
  (5009, 'INT_OLLAMA_MODEL_NOT_FOUND', 'INTEGRATION', 'ERROR', 'Requested Ollama model not available', 'Pull model (ollama pull). Verify model name.', true),
  (5010, 'INT_REINSURER_API_FAILED', 'INTEGRATION', 'ERROR', 'Reinsurer API call failed', 'Check reinsurer endpoint. Verify API credentials.', true),
  -- System / Infrastructure Errors (6000-6999)
  (6001, 'SYS_CONFIG_MISSING', 'SYSTEM', 'ERROR', 'Required system configuration is missing', 'Configure missing setting in system_config table.', true),
  (6002, 'SYS_FILE_NOT_FOUND', 'SYSTEM', 'ERROR', 'Required file not found', 'Verify file path. Check deployment artifacts.', true),
  (6003, 'SYS_DISK_FULL', 'SYSTEM', 'ERROR', 'Disk space exhausted', 'Free disk space. Check log rotation and retention.', true),
  (6004, 'SYS_MEMORY_EXHAUSTED', 'SYSTEM', 'ERROR', 'System memory exhausted', 'Check for memory leaks. Increase container memory limit.', true),
  (6005, 'SYS_SERVICE_UNAVAILABLE', 'SYSTEM', 'ERROR', 'Internal service unavailable', 'Check dependent service health. Review circuit breakers.', true),
  (6006, 'SYS_UNHANDLED_EXCEPTION', 'SYSTEM', 'ERROR', 'Unexpected internal error occurred', 'Check application logs. Contact development team.', true),
  -- Batch Processing Errors (7000-7999)
  (7001, 'BATCH_FILE_EMPTY', 'BATCH', 'ERROR', 'Uploaded batch file is empty', 'Upload file with data rows.', true),
  (7002, 'BATCH_FILE_FORMAT_INVALID', 'BATCH', 'ERROR', 'Batch file format not recognized (expected CSV/Excel)', 'Save as CSV or Excel (.xlsx). Check encoding.', true),
  (7003, 'BATCH_MISSING_REQUIRED_COLUMNS', 'BATCH', 'ERROR', 'Batch file missing required columns', 'Include all mandatory columns per template.', true),
  (7004, 'BATCH_ROW_VALIDATION_FAILED', 'BATCH', 'WARNING', 'One or more batch rows failed validation', 'Review error report. Fix data and re-upload.', true),
  (7005, 'BATCH_DUPLICATE_APPLICANT', 'BATCH', 'WARNING', 'Duplicate applicant reference in batch', 'Remove duplicates or use unique applicant_ref.', true),
  (7006, 'BATCH_PROCESSING_FAILED', 'BATCH', 'ERROR', 'Batch processing encountered fatal error', 'Check batch job logs. Resolve errors and retry.', true),
  (7007, 'BATCH_JOB_NOT_FOUND', 'BATCH', 'ERROR', 'Batch job ID not found', 'Verify job ID. Check job status.', true),
  -- Formula Engine Errors (8000-8999)
  (8001, 'FORMULA_NOT_FOUND', 'FORMULA', 'ERROR', 'No formula configured for product/formula_type', 'Configure formula in uw_formula table for this product.', true),
  (8002, 'FORMULA_STEP_INVALID', 'FORMULA', 'ERROR', 'Formula step configuration invalid', 'Check step operator, parameter, operand values.', true),
  (8003, 'FORMULA_USER_LABEL_MISSING', 'FORMULA', 'ERROR', 'Formula references user_label not provided in request', 'Include required user_label in evaluate payload.', true),
  (8004, 'FORMULA_REF_TABLE_MISSING', 'FORMULA', 'ERROR', 'Formula references reference_table with no matching row', 'Populate uw_reference_table_row for this table/key.', true),
  (8005, 'FORMULA_DIVISION_BY_ZERO', 'FORMULA', 'ERROR', 'Formula execution attempted division by zero', 'Add IF condition to handle zero denominator.', true),
  (8006, 'FORMULA_INFINITE_LOOP', 'FORMULA', 'ERROR', 'Formula execution detected infinite loop (GOTO cycle)', 'Review GOTO/IF/ELSE logic. Ensure loop termination.', true),
  (8007, 'FORMULA_MAX_ITERS_EXCEEDED', 'FORMULA', 'ERROR', 'Formula exceeded maximum step iterations', 'Simplify formula. Check for recursive GOTO.', true),
  (8008, 'FORMULA_PREM_CALC_FAILED', 'FORMULA', 'ERROR', 'Premium formula execution failed', 'Check formula steps. Verify all context variables.', true),
  (8009, 'FORMULA_BENEFIT_CALC_FAILED', 'FORMULA', 'ERROR', 'Benefit formula execution failed', 'Check benefit formula configuration for product.', true),
  -- Copilot / AI Errors (9000-9999)
  (9001, 'COPILOT_CONTEXT_BUILD_FAILED', 'COPILOT', 'ERROR', 'Failed to build case context for Copilot', 'Verify case exists. Check database connectivity.', true),
  (9002, 'COPILOT_LLM_UNAVAILABLE', 'COPILOT', 'WARNING', 'LLM service unavailable - using deterministic fallback', 'Check Ollama service. Fallback template used.', true),
  (9003, 'COPILOT_OUTPUT_VALID_FAILED', 'COPILOT', 'WARNING', 'LLM output failed validation - using fallback', 'Check prompt template. Review validation rules.', true),
  (9004, 'COPILOT_RAG_NO_RESULTS', 'COPILOT', 'INFO', 'No guideline passages found for query', 'Ingest guidelines for this product/reinsurer.', true),
  (9005, 'COPILOT_CASE_NOT_FOUND', 'COPILOT', 'ERROR', 'Case not found for Copilot request', 'Verify case_id and tenant context.', true),
  (9006, 'COPILOT_FEATURE_DISABLED', 'COPILOT', 'INFO', 'Copilot feature flag is disabled', 'Enable feature flag in system config.', true),
  -- Tenant Errors (10000-10999)
  (10001, 'TENANT_NOT_FOUND', 'TENANT', 'ERROR', 'Tenant not found', 'Verify tenant_id. Check tenant configuration.', true),
  (10002, 'TENANT_INACTIVE', 'TENANT', 'ERROR', 'Tenant is inactive', 'Contact platform admin to activate tenant.', true),
  (10003, 'TENANT_QUOTA_EXCEEDED', 'TENANT', 'WARNING', 'Tenant quota exceeded (cases, API calls, storage)', 'Upgrade plan or request quota increase.', true),
  -- Configuration Errors (11000-11999)
  (11001, 'CONFIG_MISSING_REQUIRED', 'CONFIG', 'ERROR', 'Required configuration setting is missing', 'Add missing config in system_config table.', true),
  (11002, 'CONFIG_INVALID_VALUE', 'CONFIG', 'ERROR', 'Configuration value is invalid', 'Verify config format and allowed values.', true),
  -- Security Errors (12000-12999)
  (12001, 'SEC_CSRF_FAILED', 'SECURITY', 'ERROR', 'CSRF token validation failed', 'Include valid CSRF token in request header.', true),
  (12002, 'SEC_XSS_DETECTED', 'SECURITY', 'ERROR', 'Potential XSS payload detected in input', 'Sanitize input. Do not include script tags.', true),
  (12003, 'SEC_SQL_INJECTION_DETECTED', 'SECURITY', 'ERROR', 'Potential SQL injection detected in input', 'Use parameterized queries. Validate input.', true),
  (12004, 'SEC_PATH_TRAVERSAL_DETECTED', 'SECURITY', 'ERROR', 'Path traversal attempt detected', 'Use safe file APIs. Validate file paths.', true)
ON CONFLICT (error_code) DO UPDATE SET
  error_number = EXCLUDED.error_number,
  category = EXCLUDED.category,
  severity = EXCLUDED.severity,
  description = EXCLUDED.description,
  resolution_hint = EXCLUDED.resolution_hint,
  is_active = EXCLUDED.is_active;