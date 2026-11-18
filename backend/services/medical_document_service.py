"""Medical document storage, profile mapping, and assessment helpers."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
from pathlib import Path
from typing import Any

from backend.config import cfg
from schemas.medical_extraction import MedicalExtraction, extraction_to_dict
from services.medical_validation_service import map_verified_extraction


def document_sha256(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def _storage_root() -> Path:
    root = Path(cfg.medical_document_storage_dir)
    if not root.is_absolute():
        root = Path.cwd() / root
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        root.chmod(0o700)
    except OSError:
        pass
    return root


def _fernet():
    """Use an explicit key, or derive a deployment-local key from JWT_SECRET."""
    from cryptography.fernet import Fernet

    raw = cfg.medical_document_encryption_key or cfg.jwt_secret
    if not raw:
        raise RuntimeError("Medical document encryption key is not configured")
    try:
        key = raw.encode("ascii")
        Fernet(key)
        return Fernet(key)
    except Exception:
        digest = hashlib.sha256(raw.encode("utf-8")).digest()
        return Fernet(base64.urlsafe_b64encode(digest))


def store_document(*, tenant_id: str, document_id: str, file_bytes: bytes) -> str:
    """Encrypt and store original bytes with tenant/document path isolation."""
    relative = Path(str(tenant_id)) / f"{document_id}.bin"
    root = _storage_root()
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    encrypted = _fernet().encrypt(file_bytes)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    temporary.write_bytes(encrypted)
    temporary.chmod(0o600)
    temporary.replace(path)
    path.chmod(0o600)
    return str(relative)


def load_document(storage_reference: str) -> bytes:
    root = _storage_root().resolve()
    path = (root / storage_reference).resolve()
    if root not in path.parents or path == root:
        raise ValueError("Invalid medical document storage reference")
    return _fernet().decrypt(path.read_bytes())


def delete_document(storage_reference: str) -> None:
    root = _storage_root().resolve()
    path = (root / storage_reference).resolve()
    if root in path.parents and path != root:
        path.unlink(missing_ok=True)


def mapped_profile(extraction: MedicalExtraction | dict[str, Any]) -> dict[str, Any]:
    """Return only the verified extraction plus explicit underwriting mappings."""
    return map_verified_extraction(extraction_to_dict(extraction))


def _ollama_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^\s*```(?:json)?\s*", "", text, flags=re.I)
    cleaned = re.sub(r"\s*```\s*$", "", cleaned)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        value = json.loads(match.group(0)) if match else {}
    return value if isinstance(value, dict) else {}


def explain_with_ollama(*, verified_profile: dict[str, Any], ml_result: dict[str, Any],
                        rules_result: dict[str, Any]) -> dict[str, Any]:
    """Generate a non-decision explanation from verified values only."""
    import httpx

    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    model = os.environ.get("OLLAMA_MODEL", "llava-llama3:latest")
    prompt = f"""You explain a synthetic insurance underwriting assessment for a human reviewer.
Use only the verified profile and recorded outputs below. Do not diagnose,
infer medical facts, or recommend approve, decline, or bind coverage. Return JSON only:
{{"summary":"...","risk_factors":[],"missing_information":[],"review_questions":[]}}

VERIFIED PROFILE:
{json.dumps(verified_profile, default=str)}
ML OUTPUT (synthetic-data experiment; not clinically validated):
{json.dumps(ml_result, default=str)}
RULES OUTPUT (authoritative configured rules result):
{json.dumps(rules_result, default=str)}
"""
    try:
        response = httpx.post(
            f"{host}/api/chat",
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.1, "num_predict": 800},
            },
            timeout=120,
        )
        if response.status_code != 200:
            return {"status": "unavailable", "error": f"Ollama returned {response.status_code}"}
        content = (response.json().get("message") or {}).get("content", "")
        parsed = _ollama_json(content)
        if not parsed:
            return {"status": "unavailable", "error": "Ollama returned invalid explanation JSON"}
        parsed["status"] = "completed"
        parsed["model"] = model
        return parsed
    except Exception as exc:
        return {"status": "unavailable", "error": str(exc)[:300]}


def assessment_payload(*, applicant_id: str, profile: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Merge verified medical mappings into caller-supplied non-medical context."""
    mapped = dict(profile.get("underwriting_fields") or {})
    payload = dict(context)
    payload["applicant_ref"] = applicant_id
    payload.update(mapped)
    payload["medical_profile_status"] = "VERIFIED"
    return payload
