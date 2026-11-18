"""
RiskUW AI Copilot - Prompt Templates

Jinja2 templates for:
- Summary generation
- Explain decision
- Guideline Q&A
- Fallback templates (deterministic)
"""
from __future__ import annotations

from typing import Any
import json


def render_summary_template(case_context: dict[str, Any]) -> str:
    """Render the summary prompt template."""
    template = """
You are an AI Underwriting Assistant. Generate a structured case summary for an underwriter.

CASE CONTEXT:
{{ case_context | tojson }}

OUTPUT SCHEMA (JSON only):
{
  "schema_version": "v1",
  "headline": "One-line summary of case status and key issue",
  "referral_reasons": [
    {"text": "Reason for referral", "source_ref": "rule:RULE_ID or field:path or decision:ID or exposure:sar_total"}
  ],
  "exposure": {
    "sar_total": "string from context",
    "fcl_status": "EXCEEDED|WITHIN_LIMIT|NOT_APPLICABLE",
    "nml_status": "EXCEEDED|WITHIN_LIMIT|NOT_APPLICABLE",
    "notes": ["Additional exposure notes"]
  },
  "requirements": {
    "open": [{"type": "MEDICAL_REPORT", "description": "...", "status": "REQUESTED"}],
    "received": [{"type": "FINANCIAL_DOCS", "description": "...", "status": "RECEIVED"}]
  },
  "attention_items": [
    {"text": "Item needing underwriter attention", "source_ref": "field:path or exposure:sar_total", "severity": "HIGH|MEDIUM|LOW"}
  ],
  "limitations": ["Copilot limitations for this case"]
}

RULES:
- Copy ALL numbers from context exactly — do not compute
- Every factual claim MUST have a source_ref (valid: rule:, field:, guideline:, decision:, requirement:, requirements:, system:, exposure:)
- No decision language: approve, decline, accept, reject, rate, classify
- Output valid JSON only
"""
    # Simple template rendering without Jinja2 for now
    return template.replace("{{ case_context | tojson }}", json.dumps(case_context, default=str))


def render_explain_template(case_context: dict[str, Any]) -> str:
    """Render the explain decision prompt template."""
    template = """
You are an AI Underwriting Assistant. Explain why this case was referred/declined.

CASE CONTEXT:
{{ case_context | tojson }}

OUTPUT SCHEMA (JSON only):
{
  "why_referred": [
    {"text": "Primary reason for referral", "source_ref": "rule:RULE_ID or decision:ID or exposure:sar_total"}
  ],
  "triggered_rules": [
    {"rule_id": "RULE_ID", "rule_name": "Rule Name", "hard_stop": true, "inputs": {}, "result": {}, "rationale": "..."}
  ],
  "exposure_analysis": {
    "sar_vs_fcl": "Description of SAR vs FCL",
    "nml_status": "Medical requirements status",
    "notes": ["Additional exposure analysis"]
  },
  "outstanding_requirements": [
    {"type": "MEDICAL_REPORT", "description": "...", "source_ref": "requirement:TYPE"}
  ],
  "applicable_guidelines": [
    {"doc_id": "UUID", "version": "1.0", "section": "Section", "relevance": "Why applicable"}
  ],
  "underwriter_attention": [
    {"text": "Item for underwriter attention", "source_ref": "field:path or exposure:sar_total", "priority": "HIGH|MEDIUM|LOW"}
  ]
}

RULES:
- Copy ALL numbers from context exactly
- Every claim MUST have a source_ref (valid: rule:, field:, guideline:, decision:, requirement:, requirements:, system:, exposure:)
- No decision language
- Output valid JSON only
"""
    return template.replace("{{ case_context | tojson }}", json.dumps(case_context, default=str))


def render_guideline_qa_template(question: str, passages: list[dict], case_context: dict[str, Any]) -> str:
    """Render the guideline Q&A prompt template."""
    template = """
You are an AI Underwriting Assistant. Answer the guideline question using ONLY the provided passages.

QUESTION: {{ question }}

RETRIEVED PASSAGES:
{{ passages | tojson }}

CASE CONTEXT (for reference only):
{{ case_context | tojson }}

OUTPUT SCHEMA (JSON only):
{
  "answer": "Answer based ONLY on passages. If not found, say 'Information not found in available guidelines.'",
  "passages": [
    {"doc_id": "UUID", "version": "1.0", "page": 5, "section_heading": "Section", "content": "Excerpt", "similarity_score": 0.85}
  ],
  "found": true|false
}

RULES:
- Answer MUST be grounded in passages only
- If passages don't contain answer, set found=false and say so
- No external knowledge
- No decision language
- Output valid JSON only
"""
    return template.replace("{{ question }}", question).replace(
        "{{ passages | tojson }}", json.dumps(passages, default=str)
    ).replace("{{ case_context | tojson }}", json.dumps(case_context, default=str))


def render_fallback_summary(case_context: dict[str, Any]) -> dict[str, Any]:
    """Deterministic fallback summary — no LLM required."""
    exposure = case_context.get("exposure", {})
    referral_reasons = case_context.get("referral_reasons", [])
    rules_fired = case_context.get("rules_fired", [])
    requirements = case_context.get("requirements", {})

    # Build headline
    outcome = case_context.get("decision", {}).get("outcome", "PENDING")
    product = case_context.get("proposal", {}).get("product_code", "Unknown")
    headline = f"{product} case {outcome.lower()}"

    if referral_reasons:
        headline += f" — {len(referral_reasons)} referral reason(s)"

    # Build attention items from hard-stop rules
    attention_items = []
    for rule in rules_fired:
        if rule.get("hard_stop"):
            attention_items.append({
                "text": rule.get("rationale", f"Rule {rule.get('rule_id')} triggered hard stop"),
                "source_ref": f"rule:{rule.get('rule_id')}",
                "severity": "HIGH",
            })

    # Add open requirements as attention items
    for req in requirements.get("open", []):
        attention_items.append({
            "text": f"Outstanding: {req.get('type', 'Requirement')} — {req.get('description', '')}",
            "source_ref": f"requirement:{req.get('type')}",
            "severity": "MEDIUM",
        })

    return {
        "schema_version": "v1",
        "headline": headline,
        "referral_reasons": [
            {"text": r["text"], "source_ref": r["source_ref"]}
            for r in referral_reasons
        ],
        "exposure": {
            "sar_total": exposure.get("sar_total", "NOT_CALCULATED"),
            "fcl_status": exposure.get("fcl_status", "NOT_APPLICABLE"),
            "nml_status": exposure.get("nml_status", "NOT_APPLICABLE"),
            "notes": exposure.get("notes", []),
        },
        "requirements": requirements,
        "attention_items": attention_items,
        "limitations": [
            "Generated via deterministic fallback — LLM unavailable",
            "Numbers copied from case context — not independently verified",
            "Referral reasons based on rules_fired and outstanding requirements only",
        ],
    }


def render_fallback_explain(case_context: dict[str, Any]) -> dict[str, Any]:
    """Deterministic fallback explain — no LLM required."""
    rules_fired = case_context.get("rules_fired", [])
    referral_reasons = case_context.get("referral_reasons", [])
    requirements = case_context.get("requirements", {})
    exposure = case_context.get("exposure", {})

    triggered_rules = []
    for rule in rules_fired:
        triggered_rules.append({
            "rule_id": rule.get("rule_id", "unknown"),
            "rule_name": rule.get("rule_name", rule.get("rule_id", "Unknown Rule")),
            "hard_stop": rule.get("hard_stop", False),
            "inputs": rule.get("inputs", {}),
            "result": rule.get("result", {}),
            "rationale": rule.get("rationale", ""),
        })

    outstanding = []
    for req in requirements.get("open", []):
        outstanding.append({
            "type": req.get("type", "UNKNOWN"),
            "description": req.get("description", ""),
            "source_ref": f"requirement:{req.get('type', 'unknown')}",
        })

    return {
        "why_referred": [
            {"text": r["text"], "source_ref": r["source_ref"]}
            for r in referral_reasons
        ],
        "triggered_rules": triggered_rules,
        "exposure_analysis": {
            "sar_vs_fcl": f"SAR: {exposure.get('sar_total', 'N/A')}, FCL: {exposure.get('fcl_status', 'N/A')}",
            "nml_status": exposure.get("nml_status", "NOT_APPLICABLE"),
            "notes": exposure.get("notes", []),
        },
        "outstanding_requirements": outstanding,
        "applicable_guidelines": [],
        "underwriter_attention": [
            {"text": "Generated via deterministic fallback — LLM unavailable", "source_ref": "system:fallback", "priority": "LOW"},
        ],
    }


def render_fallback_guideline_qa(question: str, passages: list[dict]) -> dict[str, Any]:
    """Deterministic fallback guideline Q&A — no LLM required."""
    if not passages:
        return {
            "answer": "No approved guidelines found matching your question for this product/reinsurer.",
            "passages": [],
            "found": False,
        }

    # Simple answer: concatenate passage excerpts
    excerpts = []
    for p in passages[:3]:  # Top 3
        content = p.get("content", "")[:200]
        excerpts.append(f"[{p.get('section_heading', 'Section')}] {content}...")

    return {
        "answer": "Based on available guidelines: " + " ".join(excerpts) + " (Full passages available in sources.)",
        "passages": [
            {
                "doc_id": str(p.get("doc_id", "")),
                "version": p.get("version", "1.0"),
                "page": p.get("page"),
                "section_heading": p.get("section_heading"),
                "content": p.get("content", "")[:500],
                "similarity_score": p.get("similarity_score", 0.0),
            }
            for p in passages
        ],
        "found": True,
    }