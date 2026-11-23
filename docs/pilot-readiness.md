# RiskUW — controlled pilot acceptance and engineering handoff

## Release position

**Local hardening work, not a production-readiness or regulatory-compliance certification.**
No deployment, customer contact, live applicant processing, credential rotation, or external-provider call was performed in this work. Preserve the existing uncommitted changes: this workspace already contained substantial unfinished implementation before this pass.

Position RiskUW as a focused life/group-benefit underwriting workbench and decision platform, not a replacement for an insurance core. Initially demonstrate synthetic cases; progress to a separately authorised shadow pilot only after the release gates below are satisfied.

## What this pass changes

- Authentication requires explicit access/MFA token purpose and a user session version. Every ordinary JWT request rechecks active/deleted user state, current role/tenant, session version, and active/trial tenant status. Flexible JWT/API-key authentication follows the same JWT checks.
- Email login resolves to the canonical username **before** checking MFA. An enrolled secret cannot be retrieved or overwritten through either MFA setup route. Enrollment, disablement, administrative password reset, self-service password reset, role change and deactivation invalidate prior user-version tokens.
- Tenant administrators cannot create/manage platform-administrator accounts or operate on users in another tenant. Tenant settings containing platform entitlements are restricted to platform administrators.
- Queue/workbench mutations verify the parent case's tenant; assignments validate the assignee's tenant and role. Requirement updates, notes, integration evidence, cession changes and audit reads receive additional tenant checks. This is focused hardening, **not an assertion that all routes have been audited**.
- Globally stored SMTP, output-delivery configuration and notification settings are platform-admin-only. File exports remain tenant-scoped, use a column allowlist, render actual row values, and escape spreadsheet-formula text. **Downloading a file no longer marks records as delivered/processed.**
- Audit integrity routing no longer conflicts with event IDs; verification compares both row digests and predecessor links. This does not settle concurrency ordering, timestamp canonicalisation, privileged database tampering or external anchoring.
- Missing/invalid product thresholds, missing products and unavailable medical-rule configuration refer rather than silently approve. Medical context preserves alcohol, tobacco cessation, medical flags, blood pressure and eGFR.
- Premium formulas are tenant-selected, bounded against GOTO loops, and reject failed steps, empty/malformed control blocks, division by zero and non-finite arithmetic. Calculation failures return null quote amounts. The primary engine refers a failed premium instead of sending it through STP.
- Single/multi-benefit intake now shares one serializer and validates the form before submitting. Queue/workbench HTTP failures reject through the common API client before showing success or clearing forms.
- Newly persisted canonical cases publish their UUID only after commit and store it in the queue. Policy lookup requires that exact UUID, a unique tenant-scoped policy and a matching detail response; absent/ambiguous links are visible errors rather than guesses. APS resolves a numeric queue identifier only through that explicit case link.
- Unsupported throughput, accuracy and STP claims have been removed from the login-page cards.

### Compatibility / deliberate fail-closed behaviour

1. Previously issued tokens without explicit purpose/session version are rejected after this code is released. Plan a coordinated sign-in requirement; **no live deployment or token revocation was executed here**.
2. `API_KEY_ENVIRONMENT=live` is the default. Use `sandbox` only for a separately configured service and isolated database. A key label alone is not a sandbox.
3. `uw_user.version` is used to revoke all older tokens for an account. This is not a per-device session registry; browser-only logout is not a verified server-side revocation flow.
4. `products` permits tenant-specific duplicate codes, but some legacy child tables still do not carry tenant IDs. Ambiguous product-child access is blocked with 409, and the primary evaluation path refers ambiguous codes. Complete the schema/reader/writer migration before enabling duplicate product codes across tenants.
5. An approval without a valid premium now requires review. Product owners must explicitly approve any intentionally unpriced/FCL workflow rather than relying on implicit fallback prices.
6. Tests no longer load the private project `.env`. The ordinary integration suite needs an explicit disposable `TEST_DATABASE_URL`; its default points to an unavailable loopback port rather than a development database.

## Pilot acceptance gates

| Gate | Required evidence before approval |
|---|---|
| Authentication | Password-only MFA challenge rejected by ordinary and flexible auth; successful MFA grants access; enrolled secret cannot be reset with a challenge; deactivation/password reset/session version change takes effect |
| Isolation | Two tenants with colliding applicant references and product codes; negative read/write tests for every enabled module and child object; no cross-tenant notifications or exported rows |
| Configuration | Versioned, signed-off product rules/rates, eligibility, thresholds and aggregation configuration; missing/ambiguous configuration cannot approve |
| Golden decision set | Agreed approval, rated, referral, decline, missing evidence/configuration and premium failure outcomes; all expected hard-stop cases match; zero unexplained discrepancies |
| Complete case journey | Agent submits → evidence retained → evaluation persisted → correct case assigned → requirements resolved/waived → authorised decision → exact policy letter → delivery acknowledged → audit links preserved |
| Medical evidence | Same evidence through single, multi-benefit, batch, agent and API paths, including explicit false/zero values; no silent schema field loss |
| Exposure | Multi-benefit and existing-policy exposure aggregated once, correct FCL/NML/retention application and boundary behaviour |
| Letters | Applicant, case, application, policy, product, outcome and premium all match the selected record; zero “first available policy” fallback |
| Delivery | Idempotency key, retry/backoff, dead-letter handling, acknowledgement and replay demonstration in an isolated downstream stub |
| Audit | Successful/failed mutations recorded with actor, tenant, before/after and case identity; integrity and concurrency tests plus retention/legal review |
| Frontend | Production TypeScript/build gates pass without silently excluding unfinished code; browser tests prove failed HTTP mutations never show success |
| Operations | Full migrations applied from scratch and upgrade tested; isolated PostgreSQL/Redis worker exercise; backup restore, least-privilege review and incident drills |
| Privacy/legal | Independent consent, retention/deletion, hospital/medical evidence handling and applicable jurisdictional review; no unverified compliance claim |

The current synthetic fixture suite exercises selected routes and SQL, **not the entire migrated production schema or complete browser journey**.

## Synthetic golden cases

Fixtures use invented users, tenants, medical values, keys and references only.

| Case | Expected contract |
|---|---|
| Clean adult / configured rules / valid formula | Approval and reproducible premium |
| Alcohol evidence at 50 units/week | Evidence reaches the rule evaluator and receives the configured debit; referral depends on the synthetic policy thresholds, not a clinical assertion |
| Medical hard stop / eligibility outside bounds | Decline with a reason; no usable quote |
| Unknown product, other tenant's product, missing/invalid thresholds | Configuration referral, not STP |
| Medical catalogue unavailable | Configuration referral, not silent built-in substitution |
| Missing formula input, GOTO cycle, malformed block, divide by zero | Error with null quote fields, finite execution |
| Premium post-processing failure | No partial annual quote leaked after downstream pricing failure |
| Same applicant reference in two tenants | Only current-tenant evidence, cases and audit records returned |
| Foreign case/requirement/cession mutation | 404/403 and unchanged stored data |
| CSV export | Tenant-only actual values, spreadsheet-safe text, no delivery acknowledgement implied |

Expand this with a full synthetic proposal/policy/letter/delivery fixture before pilot sign-off.

## Integration status matrix

| Integration | Current evidence | Pilot requirement |
|---|---|---|
| PostgreSQL | Focused routes tested against disposable local PostgreSQL using minimal synthetic tables; selected audit migration exercised | Full clean/upgrade migration and E2E data persistence test |
| Redis / batch workers | Not exercised end-to-end in this pass | Isolated enqueue/process/retry/restart test; no duplicate decisions |
| Identity, credit, labs, AML | Tenant evidence access guards tested; no live provider certification | Contract fixtures, consent, credential storage, timeout/error and vendor certification |
| SMTP | Role boundary tested; no email sent | Sandbox mailbox and recipient/tenant checks; delivery audit |
| Policy-admin handoff | Tenant CSV extraction tested; no external acknowledgement | Stub webhook/file recipient, idempotency and acknowledgement verification |
| SSO | Existing code retained; new token issuance uses current account state | Full LDAP/OIDC provider/MFA/tenant lifecycle regression suite |
| OCR / AI | Authentication required; no document or external AI call made | Synthetic document field fidelity and model/provider governance review |
| Reinsurance | Selected case/cession tenancy guards tested | Treaty ownership, automated trigger, slip and decision workflow validation |
| **Loki / Tempo (Sprint 1)** | Single-binary Loki + Tempo in docker-compose; structured JSON logs; OTLP traces; Grafana datasources provisioned | Retention policies validated; trace-to-logs correlation verified; 30d/7d retention tested |
| **Tenant Self-Service (Sprint 2)** | Admin panel: branding, users, API keys, audit log; CSS variable white-label injection | Cross-tenant isolation verified; branding applies to UI + emails; API key auth integrated with JWT flow |
| **Product Versioning (Sprint 3)** | Snapshots on create/update; diff UI (full product graph); rollback creates new version; audit trail; GC keeps last 100 | Full version history replay; diff accuracy across all child tables; rollback idempotency; GC cron verified |

## Measurement plan

Agree the carrier baseline, case mix and adjudication rules before starting. Run in shadow mode with **no automatic issuance or external decision letter** until authorised.

Report by cohort/product/decision type:
- Turnaround p50/p95, including and excluding evidence waiting time.
- Manual touches per case, referral quality and avoidable requirements.
- Medical evidence cost and cost per completed case.
- Decision concordance against an adjudicated baseline; explain each mismatch.
- Override rate and reasons (not automatically an error metric).
- Downstream acknowledged-delivery success and duplicate/retry counts.
- STP = eligible, completed cases with **no human intervention and successful downstream acknowledgement** / the agreed eligible completed population. Publish exclusions and denominator.

Set numerical commercial targets with the pilot partner; do not reuse unvalidated “99.7% accuracy”, “68% STP” or throughput claims. For security, identity and hard-stop correctness, require zero known critical failures.

## Remaining release blockers / next actions

1. **Complete the schema-level tenant-isolation review.** Legacy premium/configuration and product child routes still need consistent tenant keys and joins; defensive product-code rejection is not that migration.
2. **Unify canonical case identity and decisions.** New single/agent persistence writes the UUID link; existing unlinked queue rows are not guessed or backfilled. Numeric queue IDs and UUID canonical IDs remain distinct. Queue and workbench decisions still need one transactional domain service that updates canonical decision/policy state and validates manual pricing/authority.
3. **Full evaluation-path correctness review.** Multi-benefit FCL short-circuits, post-engine ICD debit adjustments, legacy and agent/FCL alternate paths, rider fallback pricing and partial persistence paths must be reconciled with the new primary-engine fail-closed behaviour.
4. **Complete authentication lifecycle hardening.** Challenge attempt limits, TOTP replay, forced password changes, per-session logout/revocation and SSO lifecycle coverage are not established by the focused tests.
5. **Fix the frontend release gate.** The unfinished design system has a known large TypeScript error baseline. Do not hide it using an exclusion and call the application type-safe. Browser checks remain required.
6. **Verify downstream and audit guarantees.** Persistence/notification errors can still be swallowed. A successful HTTP response or CSV download does not prove a committed end-to-end outcome. Audit-chain concurrency and stable canonicalisation remain open.
7. **Privacy/deletion and credentials.** Compliance erasure must verify actual deletion, not only status updates. A previously identified tracked key-like file requires authorised security-owner review/rotation and repository-history handling; its contents were not accessed during this pass.

### How to resume safely

Start with the focused test command in `pilot-validation.md`, then create a separate PostgreSQL/Redis environment for full migrations and a synthetic case journey. Do not use the app's `.env`, deployment scripts, existing server databases or applicant CSVs as test fixtures. Do not reset the dirty working tree.
