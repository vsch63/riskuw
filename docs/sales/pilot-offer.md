# RiskUW Design-Partner Shadow Pilot

## A practical first step for group and life underwriting teams

RiskUW is a configurable underwriting decision layer and workbench for life and
group benefits. It can evaluate submitted member/proposal information against
carrier-approved product rules, surface exposure and evidence requirements,
route exceptions to an underwriter and preserve the decision explanation for
review.

RiskUW is offered here as an evaluation beside the client's existing systems,
not as a replacement for the insurance core.

## Proposed six-to-eight-week pilot

### Scope

- One product or benefit arrangement: preferably Group Term, Credit-Life, or a
  similar group-benefit product.
- One agreed input path: CSV batch, API sample, portal entry, or a combination.
- One approved rule/rate/configuration baseline supplied or signed off by the
  client.
- Synthetic cases first; authorised anonymised data only after the client's
  privacy, security and legal approvals.
- Shadow mode: no automatic issuance, binding policy decision, external
  applicant message or unapproved provider call.
- Rules-only decisioning. Experimental AI is excluded unless separately
  approved and governed.

### Demonstration and measurement

The pilot should include a golden set covering:

1. clean approval with a reproducible premium or approved terms;
2. medical/evidence referral;
3. hard-stop or eligibility decline;
4. missing or invalid configuration referral;
5. multi-benefit/exposure or FCL/NML escalation; and
6. failed or incomplete pricing/configuration path.

The client and RiskUW agree the baseline and thresholds before measurement.
Report by product and decision type:

- decision concordance and every unexplained exception;
- turnaround time p50/p95, with evidence waiting time identified;
- manual touches per case and override reasons;
- referral and requirement quality;
- exposure calculation and aggregation exceptions;
- downstream acknowledgement, retries and duplicate behaviour where a stub is
  included; and
- audit/case identity traceability.

These are pilot measures, not pre-existing performance claims.

### Deliverables

- configured sandbox or client-approved evaluation environment;
- agreed input template/API contract and field mapping;
- versioned pilot rule/configuration baseline;
- synthetic golden-case report;
- weekly issue and decision log;
- underwriter/workbench walkthrough;
- final findings, exceptions, ROI hypotheses and production-readiness gaps;
- recommendation for stop, extend, or move to a separately authorised rollout.

## Client responsibilities

The client supplies an accountable business sponsor, underwriting/product owner,
technical contact, approved rule/rate material, baseline decisions or
adjudicators, test data, interface documentation and timely review of results.
The client remains responsible for underwriting policy, actuarial sign-off,
medical governance, regulatory obligations and any production decision.

## Commercial proposal

### Founding design-partner option

| Item | Recommended starting point |
|---|---:|
| One-time implementation/configuration | **INR 5,00,000** for India scope, or **USD 10,000** for an international scope |
| RiskUW software licence | **No charge for the first 12 months** for the first signed design partner |
| Hosting, travel, custom interfaces, penetration testing and client-specific compliance work | Quoted separately at cost or fixed scope |
| Payment | 30% at SOW signature, 40% at configured synthetic demo, 30% at final pilot report |
| Pilot support | Included during the agreed pilot window and business hours |

The amount is an anchor, not a promise to accept every scope at that price. A
smaller four-week assessment can be quoted separately; an integration-heavy or
international deployment should be priced higher.

At signature, state the post-waiver commercial model. A reasonable early-stage
range is INR 12–24 lakh or USD 25,000–50,000 per year, depending on tenant,
modules, support and volume. The future price is negotiated in the SOW and is
not a hidden obligation.

### Partner-led option

An implementation or core-platform partner may own the client relationship and
bill integration services. RiskUW supplies the decision layer, configuration
and specialist support under a non-exclusive referral or reseller agreement.
Start with a simple opportunity-by-opportunity revenue share; do not grant
territorial exclusivity before a first joint win.

## Acceptance gates

The pilot is accepted when:

- the agreed golden cases are reproduced or every difference has a documented
  explanation and owner;
- no known critical tenant-isolation or access-control failure remains in the
  pilot scope;
- missing configuration and failed premium paths do not silently approve;
- decision, case, policy/letter and audit identities can be traced where that
  path is included;
- the agreed measurements and exclusions are reported; and
- both parties agree in writing whether to stop, extend or plan a separate
  production-readiness phase.

## Terms that protect both sides

- Pilot is non-exclusive and time-limited.
- Customer owns its data and carrier-specific rules/rates supplied for the
  pilot; RiskUW retains its platform, generic components and know-how.
- No source-code transfer is included.
- No production use, binding underwriting or applicant communications are
  enabled without a separate written approval and release gate.
- No public reference, logo or case study is used without written consent.
- Any change in product, country, integration, data class or volume requires a
  written change order.

## The ask

> Would you sponsor a 25-minute fit review with one underwriting owner and one
> technology owner? If there is a fit, we will scope one product and return a
> fixed pilot plan within five business days.
