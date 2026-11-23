# RiskUW
## Underwriting Decision Platform & Workbench

### Executive summary
RiskUW is a software platform under development for configurable life and group-benefit underwriting. It brings together applicant intake, rules-based assessment, multi-benefit exposure calculations, underwriter review, pricing configuration, reinsurance workflows and downstream policy handoff. Its formula engine supports both a guided step-by-step editor and an additional direct-expression option: an authorized user can enter a familiar arithmetic formula and convert it into reviewable, plain-language steps before saving it.

The initial proposition is a focused underwriting workbench and decision layer that can be evaluated alongside an insurer's existing systems. It is not presented as a complete insurance-core replacement. Its intended value is more consistent decisions, less repetitive case handling and better visibility into referrals and evidence requirements; these benefits must be measured in a controlled pilot.

### Intended users and initial scope
Underwriters, senior underwriters, underwriting operations, product/configuration teams, agents and brokers, and integration administrators. The initial focus is individual life/term and group-benefit use cases with base covers and riders. The implementation is India-oriented, with country/currency configuration foundations; other markets require local medical, product, legal and operational validation.

### Target operating journey
Agent, API or batch submission → evidence capture → configured assessment and exposure checks → automated outcome or referral → requirements and underwriter decision → correctly linked policy/letter → downstream acknowledgement and audit.

Components of this journey exist. The complete transactional, browser and downstream-delivery journey remains an acceptance gate, not a completed production claim.

### Capability overview — intake and decisioning
**Status key:** IMPLEMENTED means present in the codebase, not independently certified or fully validated end to end. FRAMEWORK means an extension point or partial implementation. EXPERIMENTAL means unsuitable for autonomous underwriting without further validation.

**1. Applicant and distribution intake — IMPLEMENTED.** Underwriter entry, agent/broker submission and status views, applicant/member records and underwriting history; single- and multi-benefit proposals; CSV/Excel upload templates, batch jobs, record-level results, dry-run and schedule configuration.

**2. Rules-based underwriting — IMPLEMENTED.** Medical, lifestyle, occupational and financial inputs; debit/credit scoring, risk classes, hard stops and approval/referral/decline outcomes. Results expose fired rules and reasons. The primary engine refers missing configuration and failed premiums instead of silently approving.

**3. Product and medical configuration — IMPLEMENTED.** Product eligibility and limits, decision thresholds, built-in/custom rule definitions, reusable bundles, debit scales, build tables, medical standards, ICD-10 lookup and custom input labels. Effective dates and version fields exist; governed release approval and reproducible decision replay need further development.

<!-- pagebreak -->

## Capability overview — operations and extensions

**4. Multi-benefit exposure — IMPLEMENTED.** Sum at Risk (SAR), risk/exposure groups, aggregation rules, existing-policy and pending-proposal exposure, payer filters, Free Cover Limits (FCL), Non-Medical Limits (NML) and escalation thresholds. Cross-channel consistency and boundary cases remain pilot checks.

**5. Premium and formula configuration — IMPLEMENTED.** Step-based calculations, conditional logic, scales/reference tables, product-specific inputs, payment-mode factors and tax configuration. As an additional shortcut, an authorized user can enter supported arithmetic directly—for example, a rate or percentage applied to sum assured, salary or another registered input—and preview the resulting plain-language sentence representation before applying it to the existing step builder. The direct-entry path generates typed, ordered steps for review and editing; it does not replace the existing step-by-step editor, reference-table configuration or condition builder. Premium execution has bounded-loop and calculation-error checks. Carrier-approved rates and actuarial sign-off are required.

**6. Underwriter workbench — IMPLEMENTED.** Referral queues, case assignment, priority, service-level due dates, notes, requested/received/waived requirements, attending-physician statement (APS) requests and manual decisions with reasons. Authority-limit configuration exists; consistent enforcement across every decision path remains a release gate.

**7. Reinsurance workflow — IMPLEMENTED.** Reinsurer/treaty configuration, retention and ceded amounts, referral/cession records, slip recording, submission status and reinsurer-response capture. Automated triggers exist; treaty-specific processing and external exchange require validation. Live reinsurer connectivity requires separate integration and validation.

**8. Policy and output support — IMPLEMENTED.** Case-linked policy records, issuance workflow, letters, premium-payment recording and basic lapse/revival/surrender actions. Webhook/file output configuration, CSV/Excel extraction and push-status tracking are present. These are supporting modules, not a complete policy-administration system; reliable delivery and lifecycle reconciliation need completion.

**9. Dashboards and communications — IMPLEMENTED.** Outcome/risk distributions, trends, rule/debit and batch analytics, workbench SLA views, agent dashboards, in-app notifications and email hooks. Portfolio-wide metric reconciliation and audited straight-through processing (STP) definitions remain to be agreed.

**10. Developer and data interfaces — IMPLEMENTED / FRAMEWORK.** REST APIs with OpenAPI documentation; API-key creation, revocation and usage views; live/sandbox key separation. Formula parsing is also exposed through a validation/preview endpoint so the direct-entry shortcut can be checked before existing formula steps are changed. A provider framework covers identity/KYC, credit, laboratory, AML, pharmacy and driving checks. Current registered providers are mocks, not certified live connections.

**11. Document assistance — EXPERIMENTAL.** PDF/image text extraction and model-assisted field extraction for intake, including multi-document processing. Accuracy, provenance, retention and human confirmation controls need validation. The current extraction path can call an external model provider; real data requires explicit approval and suitable data-processing terms.

**12. AI underwriting assistance — EXPERIMENTAL.** Optional risk-score/narrative assistance using local ML or configured language models, with AI recommendation logging and human-comparison hooks. The local XGBoost model uses synthetic training data; clinical validity, calibration and fairness are not established. AI should remain outside autonomous decision authority.

**13. Identity and administration — IMPLEMENTED.** Tenant/user/role administration, password login, TOTP MFA, session invalidation checks, API authentication and configurable OIDC/LDAP SSO. Tenant-isolation and authentication lifecycle hardening are ongoing; no enterprise-security certification is asserted.

**14. Tenant self-service — IMPLEMENTED (Sprint 2).** Tenant admin panel for branding (logo, colors, favicon, company name), user management (invite, role change, remove), API key management (create, list, revoke), and tenant-scoped audit log viewer. White-label injection via CSS variables at app bootstrap.

**15. Product versioning — IMPLEMENTED (Sprint 3).** Immutable configuration snapshots on every product change, field-level diff UI (side-by-side, all related tables), one-click rollback to any version (creates new version preserving audit trail), version audit trail (who, when, what), and garbage collection (keeps last 100 versions per product).

**16. Audit, privacy and operations — IMPLEMENTED / FRAMEWORK.** Audit search/export, hash-chain checks, logging/redaction, retention/PII registries and erasure-request administration; container/deployment, backup/restore and monitoring foundations. Actual erasure execution is unfinished. These facilities do not establish regulatory compliance, disaster-recovery readiness or tamper-proof audit storage.

<!-- pagebreak -->

## Evaluation scope and next decision

### Architecture and integration approach
React/TypeScript web application, Python/FastAPI services, PostgreSQL persistence and Redis-backed background-task components, with container deployment assets. Hosting, data residency, isolation, availability and support arrangements require agreement and validation.

Proposed interfaces connect intake/evidence sources and downstream decision/policy systems. Each carrier or reinsurer connection requires its own scope. Compatibility with proprietary platforms and rights to underwriting content require separate agreement and validation.

### Current maturity and evidence
RiskUW is at a development and controlled-evaluation stage. The latest recorded local hardening checks passed 115 focused backend tests, 9 frontend workflow tests and 5 policy-lookup contract tests, using synthetic data and disposable or mocked services. Formula-expression coverage includes direct arithmetic conversion, registered proposal inputs, typed context fields and rejection of unsupported or ambiguous expressions. An isolated frontend bundle build passed. These are engineering checks, not measures of underwriting accuracy or business performance.

Known gates remain: frontend TypeScript errors in unfinished design-system work; complete tenant isolation; a unified transactional decision/policy flow; consistency across single, multi-benefit, batch and agent paths; full-stack/browser testing; and reliable downstream delivery. Independent security, medical/actuarial, privacy and operational reviews are required before production use. No certified performance, STP, accuracy, compliance or live-provider claim is made.

### Proposed first evaluation
- **Scope:** One agreed product or benefit arrangement, a defined evidence set and an agreed baseline. Start with synthetic cases; use authorised, appropriately protected data only after the relevant approvals.
- **Demonstration:** Show direct entry of a representative premium formula, preview its plain-language conversion, review or adjust the generated steps, and save it without removing the existing step-builder option. Then show a clean approval, medical referral, decline, missing-configuration referral, multi-benefit exposure case and premium failure, including underwriter review and exact case-to-policy identity.
- **Operating mode:** A shadow comparison, not a production rollout. No binding decisions, automatic issuance, applicant communications or live provider calls without explicit approval. Experimental AI can be excluded entirely.
- **Evidence:** Decision concordance and explained exceptions, turnaround p50/p95, manual touches, referral/requirement quality, override reasons and downstream acknowledged-delivery success. Agree the STP denominator and acceptance thresholds before measurement.

### Relevant evaluation stakeholders
A product evaluation would typically involve Life & Health underwriting and medical specialists, underwriting operations, product or digital-solutions teams, and solution architecture/security. Reinsurance operations, privacy/legal and commercial teams may participate according to the proposed use case.

### Next steps
A discovery discussion and synthetic demonstration can establish product fit, the proposed market and product scope, and the evidence required for a time-bounded technical evaluation. Any pilot or commercial arrangement would be a separate decision after due diligence.

**Product contact:** Pelican Valley | vs.chakravarthi@pelicanvalley.net | +91 8309453709

For product information, demonstrations and evaluation enquiries, please contact Pelican Valley.
