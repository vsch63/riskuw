# RiskUW Medical Document Intelligence

RiskUW now exposes a separate Medical Document Intelligence Service (MDIS) for
synthetic or appropriately authorised medical-document evaluations.

## Safety boundary

MDIS extracts factual information only. It does not diagnose, recommend an
underwriting outcome, or overwrite the authoritative applicant profile. A
reviewer must verify or reject the extraction before profile application.

The workflow is:

1. Upload one PDF or image with a tenant-scoped applicant identifier.
2. Extract factual findings with the versioned Claude extraction prompt.
3. Review the original document beside values and source evidence.
4. Confirm, edit, or reject the extraction.
5. Apply only the verified extraction to the tenant-scoped applicant profile.
6. Optionally run the existing synthetic-data ML model, configured rules, and
   Ollama explanation as separate outputs. A mandatory rule referral always
   remains in human review.

## API surface

The backend routes are under `/v1` (the deployed `/api` proxy exposes them as
`/api/v1`):

| Method | Route | Purpose |
|---|---|---|
| POST | `/medical-documents/upload` | Store one encrypted original document |
| POST | `/medical-documents/{id}/extract` | Run schema-validated extraction |
| GET | `/medical-documents/{id}/extraction` | Read extraction and review metadata |
| GET | `/medical-documents/{id}/original` | Authorised inline document preview |
| POST | `/medical-documents/{id}/verify` | Record reviewer corrections or rejection |
| POST | `/applicants/{id}/medical-profile` | Apply a verified profile only |
| POST | `/applicants/{id}/medical-assessment` | Run separate ML, rules, and explanation outputs |

## Storage and deployment

Original document bytes are encrypted before being written under
`MEDICAL_DOCUMENT_STORAGE_DIR` (default `var/medical_documents`). Set
`MEDICAL_DOCUMENT_ENCRYPTION_KEY` to a Fernet key managed through the deployment
secret system. If it is unset, the service derives a local key from
`JWT_SECRET`; production deployments should set the dedicated key and rotate it
with a controlled document re-encryption procedure.

Apply `migrations/V057__medical_document_intelligence.sql` before enabling the
new routes. The Docker deployment mounts `riskuw_medical_documents` at the
default storage location.

The current implementation is a controlled-evaluation capability. Use synthetic
documents for demonstrations. Real medical records require partner approval,
privacy/data-processing review, residency decisions, and medical/actuarial
validation.
