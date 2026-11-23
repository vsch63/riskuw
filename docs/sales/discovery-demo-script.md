# RiskUW discovery and demo script

## Goal of the first call

Do not try to close a licence on the first call. Obtain a named business
sponsor, a technical counterpart, one candidate product/workflow and a date for
a scoped pilot decision.

## 30-minute discovery agenda

| Minutes | Activity |
|---:|---|
| 0–3 | Context, roles and purpose of the call |
| 3–12 | Current workflow and pain discovery |
| 12–17 | Pilot fit, data and governance questions |
| 17–27 | Tailored synthetic demonstration |
| 27–30 | Confirm next step, owner and date |

## Questions that qualify the opportunity

### Workflow and volume

1. Which product or benefit has the most repetitive underwriting or referral
   work today?
2. Is the input mainly portal, API, spreadsheet/batch, broker or agent data?
3. What happens between submission, evidence request, underwriter decision and
   policy-system handoff?
4. What is the approximate monthly case/member volume and peak load?

### Pain and value

5. Where do cases wait or get re-keyed?
6. Which referrals are avoidable, late or difficult to explain?
7. How do you currently measure turnaround, manual touches, overrides and
   decision consistency?
8. What would make a six-to-eight-week shadow evaluation worth the team's time?

### Governance and buying process

9. Who signs off product rules, medical evidence, rates and underwriting
   outcomes?
10. Who owns the decision to run a sandbox or shadow comparison?
11. What data-residency, privacy, security, SSO, audit and procurement checks
    apply?
12. Can the team provide a synthetic or authorised anonymised template and an
    adjudicated golden set?
13. Is there an implementation budget even if the first-year software fee is
    waived?
14. What date would make the evaluation useful, and what decision follows it?

## Qualification score

Score each item 0 or 1. A serious pilot should score at least 7/10.

| Signal | 1 point when… |
|---|---|
| Pain | A specific referral, batch, evidence or handoff problem is named |
| Product | One product/benefit can be isolated |
| Volume | There is enough work to observe, not just a theoretical interest |
| Sponsor | A business owner attends or is scheduled |
| Technical owner | An architecture/integration owner is identified |
| Baseline | Current decisions or adjudicators can be provided |
| Data | Synthetic/anonymised test data is available |
| Governance | Rule, medical and actuarial sign-off path is known |
| Budget | Implementation expense is accepted in principle |
| Date | A decision or kickoff date is stated |

Disqualify or defer when the buyer wants immediate production use without
validation, demands a free unlimited build, expects RiskUW to supply approved
medical/rate content, or has no accountable sponsor.

## 25-minute synthetic demo

### 1. Frame — 2 minutes

“This is a rules-only, synthetic evaluation. RiskUW is beside the core system.
The client owns the approved rulebook; the platform exposes why a case was
approved, referred or declined. No applicant communication or issuance is
enabled.”

### 2. Submit a clean case — 3 minutes

Show applicant/member intake, product, amount, term and evidence fields. Run the
configured rule set and show outcome, risk class, premium/terms and rules fired.

### 3. Show a referral — 4 minutes

Use a medical or lifestyle exception. Show the exact triggered rule, evidence
requirement, referral status, due date and underwriter workbench path.

### 4. Show a hard stop — 3 minutes

Show a decline or ineligible case with reason and no usable quote. Emphasise
that the result is explainable and recorded, not an opaque score.

### 5. Show configuration protection — 3 minutes

Use an unknown product, missing threshold or failed premium configuration.
Show that RiskUW refers for review rather than silently approving.

### 6. Show group exposure — 4 minutes

Load a small batch or multi-benefit example. Show SAR/exposure, FCL/NML or
aggregation escalation and the records requiring review.

### 7. Show workbench and audit — 4 minutes

Assign a case, record requirement/override reasons, display the case identity
and audit trail, then show the downstream handoff boundary if included.

### 8. Show tenant self-service & white-label — 3 minutes (Sprint 2)

Open the Tenant Admin panel. Show branding (logo, colors, favicon), user
invite/role change, API key create/revoke, and audit log viewer. Demonstrate
white-label: CSS variables inject brand colors/logo into the running app
instantly — no rebuild needed.

### 9. Show product versioning — 3 minutes (Sprint 3)

Open a product's Versions tab. Show version history (v1 → v2 → v3), click
Diff to see field-level changes across all related tables (rules, thresholds,
formulas, build table, uw_scales). Click Rollback on v1 → confirm reason →
new v4 created with v1's config. Show audit trail with actor, timestamp, reason.

### 10. Close — 2 minutes

Ask: “Which of these cases resembles your operation?” Then agree one product,
one input path, one baseline and a technical scoping date.

## Follow-up within 24 hours

Send a one-page note containing:

- the problem the buyer selected;
- candidate product and data path;
- the six golden cases;
- information needed from the client;
- pilot acceptance measures;
- fixed implementation price and licence waiver; and
- next meeting date with business and technical owners.
