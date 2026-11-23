# RiskUW — remaining development and evaluation preparation

**Internal working document — not the external product brief.**

## Recommendation

There is enough implemented scope to justify an initial product discussion. There is **not yet sufficient evidence for a live carrier deployment or an unqualified production-ready claim**. Do not add more peripheral modules simply to lengthen the feature list. Prioritise one complete, reproducible underwriting journey and the controls a carrier/reinsurer will examine.

The external overview is [RiskUW Product Brief](product-brief/RiskUW-Product-Brief.md), also supplied as PDF and editable Word. It describes all major feature areas without claiming that code presence equals production readiness. This review did not deploy or modify application code, contact external organisations, access private credentials or process real applicant data.

## A. Before a substantive demonstration

| Priority | Work | Evidence of completion |
|---|---|---|
| A1 | Stabilise the frontend design system rather than hiding it from typechecking | TypeScript and production build both pass; current recorded gate has 644 errors in `frontend/src/design-system/` |
| A2 | Rehearse a synthetic six-case demonstration | Clean approval, referral, decline, missing configuration, multi-benefit exposure and failed pricing produce the agreed result; no real provider calls or applicant messages |
| A3 | Select and label the demonstration scope | One product/market; distinguish implemented features, mocks, experimental AI and unfinished modules; do not show synthetic AI scores as validated mortality or morbidity predictions |
| A4 | Finalise the product's business identity | Owner-approved organisation/contact details, IP ownership and third-party licensing position, support owner, intended evaluation proposition; do not infer these from repository access |
| A5 | Prepare a small review pack | Three-page feature brief, architecture/data-flow sketch, demo script, known-limitations sheet and acceptance criteria; keep detailed security findings in controlled diligence material |

A product introduction need not wait for every enterprise feature. A demonstration should be rehearsed and bounded, and must not be represented as a live pilot.

## B. Must complete before real applicant data or a live pilot

| Workstream | Development / validation still needed | Acceptance condition |
|---|---|---|
| Canonical workflow and persistence | One transactional service for queue/workbench/canonical case decisions; propagate approved terms and premium into the correct policy/letter; reject partial-success responses; use idempotent submissions | One stable case/application/decision identity throughout; fault injection produces no silent partial success or duplicate issuance |
| Decision parity and pricing | Reconcile single/proposal/agent/batch engines, ICD extra-debit handling, FCL shortcuts and rider pricing fallbacks; ensure missing medical evidence is not treated as a healthy answer | Same approved input/configuration produces the same justified result across channels; incomplete/failed assessment cannot issue or quote silently |
| Underwriting authority | Enforce case ownership, sum-assured/rating/product authority ceilings, supervisor escalation and reasoned override on every manual decision route | Negative HTTP tests prove an underwriter cannot exceed authority or bypass outstanding requirements through an alternate endpoint |
| Tenant isolation | Migrate legacy product-rule/pricing/configuration child tables to tenant-aware keys, queries and relationships; review all endpoints, exports, jobs and notification recipients | Two tenants with identical product/applicant references cannot read, alter, price or notify from each other's data |
| Authentication lifecycle | MFA attempt limits/replay controls, enforced password changes, explicit per-session logout/revocation, token-storage/session review and OIDC/LDAP lifecycle checks | Session revocation and MFA controls work across all authentication paths and concurrent requests |
| Credentials and security assessment | Authorised handling of the previously identified tracked key-like material; vulnerability/dependency scanning, least-privilege review, safe upload/SSRF/secrets handling and independent penetration test | Security owner documents remediation and approves the scoped environment; no unresolved critical findings |
| Live integrations and reliable delivery | Replace needed mock providers only after vendor access is agreed; contract mapping, consent, timeout/error handling; transactional outbox or equivalent durable delivery, retries, dead-letter queue, reconciliation | Known delivery failures and replays do not lose/duplicate cases; acknowledgement is distinct from download or request dispatch |
| Medical/actuarial governance | Have authorised specialists approve rules, thresholds, medical evidence requirements, exclusions, formulas, rates and test boundaries | Signed-off product rulebook and adjudicated golden-case baseline; no assumption that built-in rules are carrier/reinsurer-approved content |
| Privacy and records | Consent/purpose/evidence provenance, access controls and retention/legal holds; implement real erasure/anonymisation and prove deletion across stores/backups under policy | Erasure status cannot claim completion without verified action; jurisdiction-specific privacy/legal review and data-processing terms completed |
| Audit and replay | Immutable decision/configuration snapshots with stable versions; before/after actor records; audit-chain concurrency/canonicalisation tests and retention protection | A reviewer can reproduce an historical decision and detect prohibited alteration; no unsupported “tamper-proof” claim |
| Full-stack release/operations | Clean and upgrade migrations; PostgreSQL/Redis worker tests; browser E2E tests; resource/load tests, failure recovery, backup restore and monitoring/alerting drills | All scoped release checks pass with agreed availability, latency, recovery and support criteria |

The proposed shadow mode must be an enforced environment/data-flow control, not just a label on a slide: disable binding issuance, external applicant communications and non-approved provider calls.

## C. Enterprise product development after pilot scope is agreed

These are recommended additions or completion work, **not features to advertise as finished today**:

1. **Governed rule release:** maker-checker approvals, validation/linting, effective-date scheduling, promotion between environments, rollback and locked release bundles. Existing status/version fields are not a complete governance system.
2. **Scenario and portfolio regression tools:** compare candidate rules against an approved synthetic or authorised baseline; report changes in outcomes, evidence requests, exposure and pricing before release.
3. **Evidence management:** durable document storage with malware scanning, retention, access history, source-field provenance, extraction confidence and reviewer correction. OCR-assisted prefill alone is not a document-management system.
4. **Operational reporting:** reconcile cases/benefits/decisions across online and batch channels; define STP and processing-time denominators, baseline comparison, override quality and exportable reviewer reports. Some existing summary fields are placeholders or channel-specific.
5. **Deployment and support package:** agreed hosting/residency, segregated environments, recovery objectives, support/escalation model, runbooks, change notices, operator training and commercial licensing.
6. **Integration conformance kit:** documented contracts and schemas, synthetic samples, sandbox endpoints, error catalogues, idempotency and reconciliation guidance. Build specific integrations only after the receiving system and owner agree the interface.
7. **AI governance, only if included:** approved data and model versions, clinical/actuarial evaluation, bias/calibration and drift checks, narrative provenance, human review and a disable switch. The current synthetic-trained local model is an experiment, not a validated underwriting model.
8. **Market localisation, only if requested:** approved product wording, tax/currency/unit semantics, language/accessibility and jurisdictional rules. A country/currency selector does not establish multi-market readiness.

Avoid expanding claims, billing, commissions or other core-insurance modules until customer discovery establishes a need. The existing lightweight policy functions should remain a supporting/evaluation capability rather than a commitment to replace a policy administration system.

## D. Code-backed feature inventory behind the external brief

Presence of the paths below supports the capability description, **not an end-to-end assurance**.

| External feature area | Implementation evidence | Qualification |
|---|---|---|
| Intake / agent / batch / member records | `routers/agent_portal.py`, `batch.py`, `members.py`; `pages/EvaluatePage.tsx`, `AgentPortalPage.tsx`, `BatchJobsPage.tsx`, `MembersPage.tsx` | Scheduler/worker recovery and full cross-channel journey still need proof |
| Rules-based assessment | `services/uw_engine.py`, `routers/underwriting.py` | Primary engine hardened; alternate paths and clinical validity remain gates |
| Products / medical / custom rules | `routers/products.py`, `rules.py`, `bundles.py`, `uw_scales.py`, `medical_standards.py`, `icd10.py`, `user_labels.py` | Configurability does not prove all assignments are enforced identically in every engine path |
| **Product Versioning (NEW)** | `routers/product_versions.py`, `services/product_snapshot.py`, `components/ProductVersionList.tsx`, `components/ProductVersionDiff.tsx`, `components/RollbackConfirmModal.tsx` | **Complete: snapshots, diff UI, rollback, audit trail, GC (keep last 100)** |
| SAR / FCL / NML | `services/sar_engine.py`, `sar_service.py`, `routers/sar_config.py` | Includes pending/existing exposure configuration, risk/exposure groups and payer filters; full data-loading path needs integration checks |
| Pricing / formulas | `services/premium_engine.py`, `routers/formula.py`, `premium_formula.py`, `gst_modal.py` | Tenant selection/error guards added; legacy pricing child-schema migration still required |
| Workbench / APS / authority | `routers/workbench.py`, `queue.py`, `aps.py`, `users.py` | Authority CRUD is not proof of end-to-end authority enforcement |
| Reinsurance | `routers/reinsurance.py`, `services/ri_trigger.py`, `routers/sar_config.py` | Cession/slip and treaty configuration; no certified counterparty exchange |
| Policy / letters / handoff | `routers/policy_admin.py`, `system.py`; `pages/CasesPage.tsx`, `OutputInterfacePage.tsx` | Basic servicing only; duplicate letter-route definitions and lifecycle consistency require review |
| Analytics / notifications | `routers/analytics.py`, `notifications.py`, `services/inapp_notify.py`, `notification.py` | Some reporting is batch-specific; summary SLA placeholders differ from dedicated workbench SLA calculations |
| APIs / external evidence | `routers/api_keys.py`, `api_key_auth.py`, `integrations.py`, `services/integrations/base.py`, `mock.py` | Registered evidence providers are mocks; real adapters/certification not supplied by the framework |
| Document extraction | `routers/ocr_extract.py`; `pages/DocumentUploadPanel.tsx` | PDF/image text extraction plus external-model field extraction; provenance/accuracy/governance incomplete |
| AI assist | `services/ai_score.py`, AI decision-log hooks | XGBoost trains on synthetic data; Claude/Ollama support does not imply validated outcomes or private processing by default |
| Security / identity / tenancy | `deps.py`, `routers/auth.py`, `sso.py`, `tenants.py`, `middleware/rate_limit.py` | Focused negative tests passed; all-route audit and full SSO/lifecycle checks remain |
| Audit / privacy / operations | `routers/audit.py`, `compliance.py`, audit migrations, `services/telemetry.py`, deployment/backup assets, `monitoring/` | Erasure execute route explicitly remains a stub; audit and operational foundations are not compliance or resilience certification |

Paths are relative to `backend/` or `frontend/src/` as indicated. The earlier validation record is in [pilot-validation.md](pilot-validation.md); tests were not rerun for this documentation-only request.

## E. Suggested first conversation

Ask for a review owner rather than a purchase decision. Establish:
- Which underwriting problem, line of business and market would justify evaluation?
- Would the useful role be a decision layer, a workbench, a group-benefit exposure tool or an integration component?
- Which underwriting content could lawfully be used, and who signs off the expected outcomes?
- Which interfaces, residency requirements and security documents would reviewers require?
- What evidence would justify a sandbox demonstration, and what separate gates would justify a pilot?

**Before forwarding:** verify the Pelican Valley contact details and confirm organisation/IP/licensing details. The external brief is recipient-neutral, with no recipient-specific or draft labels. Send that brief, not this internal backlog or raw repository/security notes. Do not use another organisation's branding or imply endorsement, existing integration, approved medical content or a partnership that has not been agreed.
