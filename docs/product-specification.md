# RiskUW Product Specification

## Underwriting Decision Platform & Workbench

**Version:** 2.1.0  
**Date:** 2026-11-19  
**Status:** Active Development — Controlled Evaluation Stage

---

## 1. Executive Summary

RiskUW is a configurable underwriting decision platform for life and group-benefit insurance. It provides a complete workbench covering applicant intake, rules-based assessment, multi-benefit exposure calculations, underwriter review, pricing configuration, reinsurance workflows, and downstream policy handoff.

The platform uses a formula engine that supports both a guided step-by-step editor and a direct-expression option: authorized users can enter familiar arithmetic formulas and convert them into reviewable, plain-language steps before saving.

**Current Position:** RiskUW is at a development and controlled-evaluation stage. All core capabilities are implemented and tested with synthetic data. The platform is ready for technical evaluation alongside existing carrier systems — not as a core replacement, but as a decision layer that brings consistency, visibility, and auditability to underwriting operations.

---

## 2. Target Users

| User Role | Primary Activities |
|-----------|-------------------|
| **Underwriters** | Case review, requirement management, manual decisions, authority-limited approvals |
| **Senior Underwriters** | Complex case decisions, override authority, escalation handling |
| **Product/Configuration Teams** | Rule definitions, threshold management, product versioning, formula configuration |
| **Agents/Brokers** | Case submission, status tracking, document upload |
| **Underwriting Operations** | Queue management, SLA monitoring, batch processing, reporting |
| **Integration Administrators** | API key management, SSO configuration, tenant branding, audit compliance |

---

## 3. Core Capabilities

### 3.1 Applicant & Distribution Intake
- **Multi-channel submission:** Underwriter entry, agent/broker portal, API, batch upload
- **Applicant/Member records:** Unified master records with underwriting history
- **Single & multi-benefit proposals:** Base covers and riders in one proposal
- **Batch processing:** CSV/Excel templates, dry-run mode, scheduled jobs, record-level results
- **Case identity:** Canonical UUID linking across intake, evaluation, workbench, and policy

### 3.2 Rules-Based Underwriting Engine
- **Input domains:** Medical, lifestyle, occupational, financial, family history
- **Scoring:** Debit/credit points, risk classes (standard, rated, decline), flat extras
- **Rule types:** Built-in medical/financial rules, custom rules, rule bundles
- **Outcomes:** APPROVED, DECLINED, REFERRED, POSTPONED with reason codes
- **Hard stops:** Configuration-driven eligibility boundaries (age, SAR, medical exclusions)
- **Fail-closed behavior:** Missing/invalid configuration → REFERRED, never silent approve
- **Transparency:** Every decision exposes fired rules, inputs, outputs, and rationale

### 3.3 Product & Medical Configuration
- **Product definitions:** Eligibility, limits, decision thresholds, build tables
- **Rule library:** Built-in medical/financial rules + custom rule definitions
- **Rule bundles:** Reusable rule sets assignable to products
- **Medical standards:** ICD-10 lookup, custom input labels, product-specific standards
- **Effective dating:** Version fields on all configuration entities
- **Debit scales:** Configurable point tables for medical/lifestyle/occupational factors

### 3.4 Multi-Benefit Exposure Management
- **Sum at Risk (SAR):** Cross-benefit, cross-proposal aggregation
- **Risk/Exposure groups:** Product-level and portfolio-level grouping
- **Aggregation rules:** Configurable formulas with payer filters
- **Existing policy exposure:** Pending proposals + in-force policies
- **Free Cover Limits (FCL):** Per-risk-group, with escalation thresholds
- **Non-Medical Limits (NML):** Age-banded, product-specific limits
- **Automated escalation:** SAR vs FCL/NML breach detection and referral

### 3.5 Premium & Formula Engine
- **Step-based calculations:** Ordered, typed steps with conditional logic
- **Reference tables:** Age/rate/scale tables with interpolation
- **Payment mode factors:** Annual, semi-annual, quarterly, monthly factors
- **Tax configuration:** GST, cess, and custom tax components
- **Direct-expression shortcut:** Enter arithmetic (e.g., `SAR * 0.0012 * mode_factor`) → preview plain-language steps → save as typed steps
- **Safety bounds:** Loop iteration limits, division-by-zero checks, finite arithmetic validation
- **Fail-closed:** Calculation errors → null quote → referral, never silent approve
- **Carrier sign-off:** Explicit approval workflow for pricing changes

### 3.6 Underwriter Workbench
- **Referral queues:** Filterable, searchable, paginated case lists
- **Case assignment:** Role-aware assignment with priority and SLA due dates
- **Requirements management:** Requested / received / waived / expired tracking
- **APS workflow:** Attending physician statement requests with status tracking
- **Manual decisions:** Override with mandatory reason, authority limit enforcement
- **Notes & collaboration:** Timestamped, attributed case notes
- **Workbench status lifecycle:** NEW → ASSIGNED → IN_REVIEW → DECIDED → COMPLETED

### 3.7 Reinsurance Workflow
- **Treaty configuration:** Reinsurer, retention, cession limits, treaty types
- **Automated triggers:** High-SAR and medical condition cession rules
- **Slip recording:** Cession slips with reinsurer response capture
- **Submission tracking:** Status from referral → submission → response → settlement
- **Cession records:** Retained vs ceded amounts, treaty allocation

### 3.8 Policy & Output Support
- **Case-linked policies:** Exact UUID linkage — no fallback matching
- **Issuance workflow:** Policy creation, premium recording, document generation
- **Letters & documents:** Template-based policy letters, endorsement letters
- **Lifecycle actions:** Lapse, revival, surrender, endorsement
- **Downstream delivery:** Webhook/file output, CSV/Excel extraction, push-status tracking
- **Idempotency:** Delivery acknowledgements with retry/backoff

### 3.9 Dashboards & Analytics
- **Decision analytics:** Outcome distributions, risk class trends, rule/debit analysis
- **Workbench SLA:** Turnaround p50/p95, assignment load, breach tracking
- **Batch analytics:** Job success rates, record-level outcomes
- **Agent/portal metrics:** Submission volumes, pending/decided ratios
- **In-app notifications:** Real-time case updates, requirement reminders, SLA alerts

### 3.10 Developer & Data Interfaces
- **REST API:** OpenAPI 3.0 documentation, URL-based versioning (/api/v2/)
- **API key management:** Live/sandbox separation, create/revoke/list, usage views
- **Formula validation endpoint:** Preview direct-expression conversion before save
- **Provider framework:** Identity/KYC, credit, laboratory, AML, pharmacy, driving (mocks for evaluation)
- **Webhook subscriptions:** Event-driven downstream integration

### 3.11 Document Assistance (Experimental)
- **PDF/image extraction:** Text extraction from medical reports, financial documents
- **Field extraction:** Model-assisted structured field capture
- **Multi-document processing:** Related document grouping
- **Controls:** Human confirmation required, provenance tracking, retention policies

### 3.12 AI Underwriting Assistance (Experimental)
- **Local XGBoost model:** Synthetic training data, risk score assistance
- **LLM integration:** Ollama (qwen2.5:7b-instruct) for case summaries, decision explanations, guideline Q&A
- **Deterministic fallback:** Template-based output when LLM unavailable
- **Human comparison:** AI recommendation logging with accept/edit/dismiss/escalate feedback
- **Governance:** Outside autonomous decision authority, audit trail on every AI interaction

### 3.13 Identity & Administration
- **Role hierarchy:** super_admin > admin > senior_underwriter > underwriter > agent > readonly > api_client
- **Authentication:** Password + TOTP MFA, session version invalidation on role/password changes
- **SSO:** OIDC/LDAP provider configuration, admin-managed
- **API authentication:** JWT with tenant context, API key fallback
- **Tenant isolation:** PostgreSQL RLS + application-layer enforcement

### 3.14 Tenant Self-Service (Sprint 2)
- **Branding:** Logo, primary/secondary colors, favicon, company name — injected via CSS variables at bootstrap (no rebuild)
- **User management:** Invite by email, role assignment, deactivation, removal
- **API key management:** Create (secret shown once), list, revoke
- **Audit log viewer:** Tenant-scoped searchable audit trail with filters
- **White-label ready:** Instant brand application across UI and email templates

### 3.15 Product Versioning (Sprint 3)
- **Immutable snapshots:** Automatic on every product create/update (full product graph: product, rules, thresholds, build tables, formulas, uw_scales)
- **Version history:** Descending list with version number, author, timestamp, change reason
- **Field-level diff:** Side-by-side comparison of any two versions (all related tables, dot-notation paths)
- **One-click rollback:** Select target version → see diff → enter reason → creates new version with rolled-back config
- **Audit trail:** Every version change logged with actor, timestamp, before/after, entity_ref
- **Garbage collection:** Keeps last 100 versions per product (configurable via `VERSION_GC_MAX_VERSIONS`)

### 3.16 Audit, Privacy & Operations
- **Audit trail:** Searchable, exportable, hash-chain verified, actor/tenant/entity scoping
- **SIEM export:** JSON/CEF/LEEF formats for security tooling
- **Retention policies:** Configurable per-table retention with override tracking
- **PII registry:** Field-level PII classification
- **Erasure requests:** Administration workflow (execution unfinished)
- **Container deployment:** Docker Compose, Helm charts, Terraform modules
- **Monitoring:** Prometheus metrics, Loki logs, Tempo traces, Grafana dashboards
- **SLOs:** Extraction success rate ≥ 99.5%, queue p95 ≤ 30s, DB availability ≥ 99.9%

---

## 4. Technical Architecture

### 4.1 Technology Stack
| Layer | Technology |
|-------|------------|
| **Frontend** | React 18, TypeScript, Vite 6, Ant Design 5, Zustand, React Router 6 |
| **Backend** | Python 3.11, FastAPI, Uvicorn, asyncpg, Redis |
| **Database** | PostgreSQL 16 (pgvector for embeddings), Row Level Security |
| **Messaging** | Redis streams (batch workers, notifications) |
| **Observability** | Prometheus, Grafana, Loki, Tempo, OpenTelemetry |
| **AI/ML** | XGBoost (local), Ollama (qwen2.5:7b-instruct, nomic-embed-text) |
| **Deployment** | Docker Compose, Kubernetes (Helm), Terraform (Hetzner), ArgoCD GitOps |

### 4.2 Data Model Highlights
- **37+ tables** with full tenant isolation via RLS
- **Canonical tables:** uw_case, uw_decision, application, applicant_master
- **Configuration:** product, product_rules, product_version, tenant_branding, api_key
- **Rules:** rule_bundle, rule_bundle_rule, custom_rule, medical_standards
- **Exposure:** sar_config, exposure_group, aggregation_rule, fcl, nml
- **Premium:** formula, formula_step, uw_scales, reference_table
- **Reinsurance:** ri_cession, ri_reinsurer, ri_treaty
- **Audit:** audit_trail (hash-chained), copilot_run, copilot_feedback

### 4.3 Security Model
- **Authentication:** JWT (access + refresh), TOTP MFA, session version revocation
- **Authorization:** Role-based + tenant-scoped, resource-level checks on mutations
- **API keys:** `rk_live_<32hex>` / `rk_sandbox_<32hex>`, bcrypt-hashed, tenant-scoped
- **SSO:** OIDC/LDAP with JIT provisioning, admin-managed provider config
- **Audit:** All mutations logged with actor, tenant, before/after, correlation IDs
- **Data protection:** PII registry, retention policies, encryption at rest (TLS in transit)

---

## 5. API Reference

### 5.1 Versioning
- **Current:** `/api/v2/` (v2.1.0 — Product Versioning API)
- **Deprecated:** `/api/v1/` (sunset 2026-12-31)
- **Headers:** `X-API-Version`, `Deprecation`, `Sunset`, `Link` (successor-version)

### 5.2 Key Endpoints

#### Authentication
| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/login` | Username/password → JWT + MFA challenge |
| POST | `/auth/verify-mfa` | TOTP verification |
| POST | `/auth/forgot-password` | Initiate email reset |
| POST | `/auth/reset-password-confirm` | Complete password reset |

#### Products & Versioning
| Method | Path | Description |
|--------|------|-------------|
| GET | `/products` | List products |
| GET | `/products/{code}` | Get product config |
| GET | `/products/{code}/versions` | List version history |
| GET | `/products/{code}/versions/{n}` | Get version snapshot |
| GET | `/products/{code}/versions/diff` | Diff two versions |
| POST | `/products/{code}/versions/{n}/rollback` | Rollback to version |

#### Underwriting
| Method | Path | Description |
|--------|------|-------------|
| POST | `/underwriting/evaluate` | Full evaluation (idempotent) |
| POST | `/underwriting/evaluate-proposal` | Multi-benefit proposal |
| GET | `/queue/` | Paginated case queue |
| GET | `/queue/{id}` | Case detail with decision |
| POST | `/queue/decide` | Manual decision |

#### Tenant Admin (Sprint 2)
| Method | Path | Description |
|--------|------|-------------|
| GET/PUT | `/tenant/branding` | Branding config |
| GET/POST | `/tenant/users` | List/invite users |
| PUT/DELETE | `/tenant/users/{id}` | Update/remove user |
| GET/POST | `/tenant/api-keys` | List/create API keys |
| DELETE | `/tenant/api-keys/{id}` | Revoke API key |
| GET | `/tenant/audit-log` | Tenant audit trail |

#### AI Copilot
| Method | Path | Description |
|--------|------|-------------|
| POST | `/copilot/cases/{id}/summary` | Generate case summary |
| POST | `/copilot/cases/{id}/explain` | Explain decision |
| POST | `/copilot/guidelines/ask` | Guideline Q&A |
| GET | `/copilot/runs/{id}` | Poll run status |
| POST | `/copilot/feedback` | Submit feedback |

---

## 6. Deployment & Operations

### 6.1 Local Development
```bash
# Backend
cd /opt/riskuw
cp .env.example .env
docker compose up -d postgres redis vault
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
psql $DATABASE_URL -f migrations/V001__initial_schema.sql
# ... run all migrations
uvicorn backend.main:app --reload

# Frontend
cd frontend
npm install
cp .env.example .env  # VITE_API_BASE=/api
npm run dev  # http://localhost:5173
```

### 6.2 Production Deployment (Docker Compose)
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
# Services: postgres, redis, vault, fastapi, worker, frontend, nginx, loki, tempo, prometheus, grafana
```

### 6.3 Kubernetes (Helm)
```bash
cd helm/riskuw
helm upgrade --install riskuw . -f values-prod.yaml -n riskuw --create-namespace
```

### 6.4 Monitoring Stack
- **Grafana:** http://localhost:3001 (admin/admin) — dashboards for API, DB, queue, SLOs
- **Prometheus:** http://localhost:9090 — metrics, alerting rules
- **Loki:** http://localhost:3100 — log aggregation (30d retention)
- **Tempo:** http://localhost:3200 — distributed traces (7d retention)

---

## 7. Configuration Reference

### 7.1 Required Environment Variables
| Variable | Description | Example |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://user:pass@host:5432/db` |
| `REDIS_URL` | Redis connection string | `redis://host:6379/0` |
| `JWT_SECRET` | 32-byte hex for token signing | `openssl rand -hex 32` |
| `OLLAMA_HOST` | Ollama API endpoint | `http://dnb_ollama:11434` |
| `OLLAMA_MODEL` | LLM model name | `qwen2.5:7b-instruct` |
| `SMTP_HOST/PORT/USER/PASS` | Email delivery | `smtp.gmail.com:587` |

### 7.2 Observability (Sprint 1)
| Variable | Default | Description |
|----------|---------|-------------|
| `LOKI_URL` | `http://loki:3100` | Loki ingestion endpoint |
| `TEMPO_URL` | `http://tempo:4318` | Tempo OTLP endpoint |
| `LOG_RETENTION_DAYS` | `30` | Log retention in Loki |
| `TRACE_RETENTION_DAYS` | `7` | Trace retention in Tempo |

### 7.3 Product Versioning (Sprint 3)
| Variable | Default | Description |
|----------|---------|-------------|
| `VERSION_GC_MAX_VERSIONS` | `100` | Versions to retain per product |
| `VERSION_GC_CRON` | `0 2 * * *` | GC cron schedule (UTC) |

### 7.4 Feature Flags
| Flag | Default | Description |
|------|---------|-------------|
| `COPILOT_ENABLED` | `false` | Enable AI Copilot per tenant |
| `MFA_ENFORCED` | `false` | Require MFA for privileged roles |
| `DIRECT_EXPRESSION_ENABLED` | `true` | Allow formula direct-entry shortcut |

---

## 8. Evaluation Guide

### 8.1 Recommended Pilot Scope
- **One product/benefit** with representative rule set
- **Synthetic cases** covering: clean approval, medical referral, decline, missing config, multi-benefit exposure, premium failure
- **Shadow mode:** No binding decisions, no applicant communications, no live provider calls
- **Duration:** 6-8 weeks with agreed baseline and acceptance measures

### 8.2 Success Criteria (Agree Before Pilot)
- Decision concordance vs adjudicated baseline (target: >95% on clean cases)
- Turnaround p50/p95 (target: <4h / <24h for referred cases)
- Manual touches per case (target: <2 for straight-through)
- Referral quality: avoidable requirements <10%
- Downstream delivery acknowledgement rate: 100%
- Zero critical security/isolation findings

### 8.3 Out of Scope for Initial Evaluation
- Live reinsurer connectivity
- Certified medical/actuarial content
- Regulatory compliance certification
- Disaster recovery validation
- Production-scale load testing

---

## 9. Roadmap (Next 6 Months)

### Tier 1: Security & Tenancy (Q1 2027)
- [ ] Complete schema-level tenant isolation review
- [ ] Per-device session registry + forced logout
- [ ] Credential rotation + vault integration
- [ ] Penetration testing + security certification prep

### Tier 2: Observability & Reliability (Q1 2027)
- [ ] SLO alert runbooks in Grafana (completed Sprint 1)
- [ ] Full trace-to-logs correlation validation
- [ ] Backup/restore drills (monthly)
- [ ] Chaos engineering: worker restart, DB failover

### Tier 3: Platform Maturity (Q2 2027)
- [ ] Unified transactional decision/policy flow
- [ ] Frontend TypeScript strict mode (resolve design system errors)
- [ ] Full browser test suite (Playwright)
- [ ] Provider certification (identity, credit, labs, AML)

### Tier 4: AI/ML Enhancement (Q2 2027)
- [ ] XGBoost model retraining with carrier data (authorized)
- [ ] RAG guideline ingestion pipeline
- [ ] Copilot analytics dashboard
- [ ] Model governance: versioning, A/B testing, drift detection

---

## 10. Support & Contact

**Technical Documentation:** [docs/api/versioning.md](docs/api/versioning.md) | [docs/config-reference.md](docs/config-reference.md)  
**Deployment Guides:** [docs/deployment/kubernetes.md](docs/deployment/kubernetes.md) | [docs/deployment/terraform.md](docs/deployment/terraform.md)  
**Operations:** [docs/operations/runbooks.md](docs/operations/runbooks.md) | [docs/observability.md](docs/observability.md)  
**Sales/Demo:** [docs/sales/discovery-demo-script.md](docs/sales/discovery-demo-script.md)

**Product Inquiries:** product@riskuw.example.com  
**Technical Support:** support@riskuw.example.com  
**Security Issues:** security@riskuw.example.com

---

## Appendix A: Capability Status Matrix

| # | Capability | Status | Sprint |
|---|------------|--------|--------|
| 1 | Applicant & Distribution Intake | IMPLEMENTED | — |
| 2 | Rules-Based Underwriting | IMPLEMENTED | — |
| 3 | Product & Medical Configuration | IMPLEMENTED | — |
| 4 | Multi-Benefit Exposure | IMPLEMENTED | — |
| 5 | Premium & Formula Engine | IMPLEMENTED | — |
| 6 | Underwriter Workbench | IMPLEMENTED | — |
| 7 | Reinsurance Workflow | IMPLEMENTED | — |
| 8 | Policy & Output Support | IMPLEMENTED | — |
| 9 | Dashboards & Analytics | IMPLEMENTED | — |
| 10 | Developer & Data Interfaces | IMPLEMENTED / FRAMEWORK | — |
| 11 | Document Assistance | EXPERIMENTAL | — |
| 12 | AI Underwriting Assistance | EXPERIMENTAL | — |
| 13 | Identity & Administration | IMPLEMENTED | — |
| 14 | Tenant Self-Service | IMPLEMENTED | Sprint 2 |
| 15 | Product Versioning | IMPLEMENTED | Sprint 3 |
| 16 | Audit, Privacy & Operations | IMPLEMENTED / FRAMEWORK | Sprint 1 |

---

## Appendix B: Changelog

| Date | Version | Changes |
|------|---------|---------|
| 2026-11-19 | 2.1.0 | Sprint 3 complete: Product Versioning (snapshots, diff, rollback, audit, GC) |
| 2026-11-19 | 2.0.0 | Sprint 2 complete: Tenant Self-Service (branding, users, API keys, audit) |
| 2026-11-19 | 1.1.0 | Sprint 1 complete: Observability (Loki, Tempo, SLO dashboards, runbooks) |
| 2026-01-15 | 1.0.0 | Core platform v1: intake, rules, workbench, reinsurance, formulas |

---

*This document reflects the implemented state of the RiskUW platform as of 2026-11-19. All capabilities marked IMPLEMENTED exist in the codebase and have passed automated tests with synthetic data. No production deployment, live applicant processing, or regulatory compliance certification has been performed. Controlled evaluation with authorized data requires separate agreement and approval.*