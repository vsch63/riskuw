# RiskUW — validation record and resume point

Status: **local, uncommitted changes; not deployed**. Repository `/opt/riskuw`, branch `main`, base commit `cace9f9`. The existing modified/untracked work was preserved. This record covers the current hardening pass, not every change in the workspace.

See [pilot-readiness.md](pilot-readiness.md) for acceptance gates, compatibility decisions, integration status and unresolved release blockers.

## Checks actually run

| Check | Result | Scope / limitation |
|---|---|---|
| Backend focused suite | **115 passed**, no skipped cases in this run | 69 new synthetic security/decision/linkage tests plus 46 existing SAR/formula regressions |
| Frontend workflow tests | **9 passed** | Shared serialization and actual submit handlers with controlled React state; real Axios requests against a local synthetic HTTP server; not a browser test |
| Exact policy filter contract | **5 passed** | FastAPI router with fake authentication/database; query contract, validation and role checks, not full policy persistence |
| Python syntax | **122 files parsed** | AST validation for `backend/**/*.py` |
| Targeted imports | **20 modules imported** | Synthetic environment, no application startup or database/provider connection |
| Whitespace check | **Passed** | `git diff --check` |
| Frontend TypeScript | **Failed: 644 errors, all in `src/design-system/`** | Same count as the pre-existing baseline; no errors reported outside that directory. Nothing was excluded to hide failures |
| Vite production bundle | **Passed** | `.env` loading disabled; generated only in `/tmp/riskuw-final-build-0RJGiz`; large JS chunk warning (~2.52 MB uncompressed) remains |
| Full migrated PostgreSQL/Redis suite | **Not run** | Disposable focused tests use PostgreSQL 14 and controlled schema subsets, not the full migration chain |
| Browser complete case journey | **Not run** | Requires the controlled full stack and workflow reconciliation |
| External-provider, SMTP, PAS and live data checks | **Not run** | Intentionally not authorised/executed |
| Lint, penetration/security assessment, compliance certification | **Not established by this pass** | AST parsing and focused negative tests are not substitutes |

### Backend tests

From `/opt/riskuw`:

```bash
PYTHONPATH=backend pytest -q \
  backend/tests/test_pilot_security.py \
  backend/tests/test_pilot_boundaries.py \
  backend/tests/test_pilot_decisions.py \
  backend/tests/test_pilot_case_linkage.py \
  backend/tests/test_sar_engine.py \
  backend/tests/test_sar_engine_regression.py
```

The new fixtures start their **own** temporary PostgreSQL instance with TCP disabled, a private temporary Unix-socket directory, synthetic users/tenants and no application credentials. They stop it and delete the temporary files on completion. PostgreSQL `initdb`/`postgres` must be installed and tests run as a non-root user. Missing binaries cause an explicit skip; a skipped run is not equivalent to the 115-case result above.

`backend/tests/conftest.py` no longer reads the repository `.env` or reuses development DB passwords. The ordinary seeded integration tests need an explicitly configured disposable `TEST_DATABASE_URL`; do not point it at an existing deployment. Tests disable Vault secret resolution.

Covered behaviour includes:
- MFA purpose separation, enrollment protection, canonical email login and post-enrollment token invalidation.
- Account deletion/disablement, password-reset/session-version revocation, role change and tenant suspension checks.
- Tenant-administrator privilege boundaries; foreign notes, assignments, requirements, integration evidence, cessions and audit records.
- Platform-only SMTP/delivery configuration access and API-key environment separation.
- Audit route matching and forged predecessor detection after applying the audit migration to synthetic tables.
- Safe tenant exports with actual data cells, formula-escaped text and no implied downstream acknowledgement.
- Missing/invalid configuration, medical field propagation, alcohol debit under synthetic thresholds, formula failure/cycle boundaries and premium-error referral.
- Tenant-specific formula selection and rejection of ambiguous legacy product-child configuration.
- Canonical application/case/decision persistence, exact queue UUID linkage, linked APS requests, rejection of unlinked guesses, and supported queue decision outcomes with saved reason/actor notes.

The case-linkage tests reuse selected table definitions from `V001__initial_schema.sql` plus explicit later columns. They do **not** assert that all migrations, foreign keys or production triggers work together.

### Frontend tests

```bash
cd /opt/riskuw/frontend
node --test tests/workflows.test.cjs
../venv/bin/python tests/policy_lookup_test.py
node_modules/.bin/tsc --noEmit
```

The third command currently exits nonzero. Diagnostic log from this pass: `/tmp/riskuw-frontend-typecheck-final.log`.

Safe isolated Vite build (does not overwrite the app build directory or load `.env`):

```bash
cd /opt/riskuw/frontend
VITE_API_BASE=/api node --input-type=module - <<'JS'
import { build } from 'vite';
import { mkdtempSync } from 'node:fs';
const outDir = mkdtempSync('/tmp/riskuw-build-');
await build({ envFile: false, build: { outDir, emptyOutDir: true } });
console.log(outDir);
JS
```

`package.json`'s build script is Vite-only; a successful bundle therefore does **not** mean TypeScript passed.

## Main changed paths in this pass

- Authentication: `backend/deps.py`, `api_key_auth.py`, `routers/auth.py`, `config.py`.
- Isolation/workflow: `backend/services/case_access.py`; `routers/queue.py`, `workbench.py`, `integrations.py`, `tenants.py`, `reinsurance.py`, `audit.py`, `system.py`, `ocr_extract.py`, `bundles.py`, `products.py`, `rules.py`; pooled-connection cleanup in `database.py`.
- Decisions and identity: `backend/services/uw_engine.py`, `premium_engine.py`, `routers/premium_formula.py`, `underwriting.py`, `policy_admin.py`. Existing batch-worker signature fix was retained/import-checked, not exercised through Redis.
- UI: `frontend/src/utils/serializeApplicant.ts`, `src/api/client.ts`, and `pages/EvaluatePage.tsx`, `CasesPage.tsx`, `QueuePage.tsx`, `WorkbenchPage.tsx`, `LoginPage.tsx`.
- Tests: four `backend/tests/test_pilot_*.py` modules, safe test configuration, and `frontend/tests/`.

## Compatibility to review before any release

- Explicit-purpose/session-version tokens require users to sign in again after release; old ambiguous JWTs will not be accepted.
- Configure `API_KEY_ENVIRONMENT` separately for sandbox/live instances; it defaults to `live`.
- Platform-global delivery/SMTP settings are no longer accessible to tenant admins.
- Queue decisions require a nonblank reason. Errors now remain visible instead of producing success notifications.
- File export is not a delivery acknowledgement and no longer marks rows processed.
- Newly persisted single/agent case records supply exact queue → case UUID linkage. Existing unlinked rows remain unavailable for policy lookup/APS until an authorised, unambiguous reconciliation is designed.
- Missing configuration or failed premiums refer instead of approving. Duplicate tenant product codes may be blocked pending migration of legacy child tables.

## Next concrete work

1. **Resolve the TypeScript gate**: inspect `/tmp/riskuw-frontend-typecheck-final.log` and `frontend/src/design-system/`; fix missing/incompatible dependencies, exports and component interfaces without excluding errors from the gate.
2. Provision a **separate**, synthetic PostgreSQL/Redis stack; run the real clean/upgrade migrations and seeded integration tests.
3. Replace split queue/workbench/canonical decision mutations with one transactional service, validate manual pricing and authority limits, and run a browser journey through the exact policy letter and acknowledged downstream delivery.
4. Complete the route/schema tenant-isolation audit, MFA attempt/replay/logout checks and audit/retention/credential incident follow-up documented in `pilot-readiness.md`.

No development servers or disposable PostgreSQL test instances need to be kept running to resume this work. Do not run deployment or credential-rotation commands as part of these checks.
