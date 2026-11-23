"""
RiskUW AI Copilot - Model Gateway

Handles LLM calls with deterministic fallback.
"""
from __future__ import annotations

from typing import Any
import json

from backend.services.copilot_prompts import (
    render_summary_template,
    render_explain_template,
    render_guideline_qa_template,
    render_fallback_summary,
    render_fallback_explain,
    render_fallback_guideline_qa,
)


class ModelError(Exception):
    """Raised when model call fails and no fallback available."""
    pass


class ModelGateway:
    """
    Model Gateway with fallback chain:
    1. Local Ollama (qwen2.5:7b-instruct)
    2. Deterministic template fallback
    """

    def __init__(self):
        import os
        import logging
        self.logger = logging.getLogger("model_gateway")
        ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        self.ollama_url = f"{ollama_host}/api/generate"
        # Timeout for Ollama calls - summary/explain prompts are large and need more time
        # OLLAMA_KEEP_ALIVE=-1 keeps model loaded, but first request after idle can take 10-15s
        self.timeout = 30  # 30 seconds - allow time for model inference

    async def complete(
        self,
        model_config: dict[str, Any],
        run_type: str,
        case_context: dict[str, Any] | None = None,
        question: str | None = None,
        passages: list[dict] | None = None,
    ) -> dict[str, Any]:
        """
        Complete a prompt with fallback chain.

        Args:
            model_config: Configuration dict with model_id, temperature, max_tokens
            run_type: "summary" | "explain" | "guideline_qa"
            case_context: Full case context for summary/explain
            question: Question for guideline_qa
            passages: Retrieved passages for guideline_qa

        Returns:
            Parsed JSON response

        Raises:
            ModelError: If all fallbacks fail
        """
        model_id = model_config.get("model_id", "qwen2.5:7b-instruct")
        temperature = model_config.get("temperature", 0.1)

        # Build prompt for Ollama
        prompt = self._build_prompt(run_type, case_context, question, passages)

        # Try primary model (Ollama)
        try:
            result = await self._call_ollama(prompt, model_id, temperature)
            parsed = json.loads(result)
            self.logger.info(f"Ollama call succeeded for {run_type}")
            return parsed
        except Exception as e:
            self.logger.warning(f"Ollama call failed for {run_type}: {type(e).__name__}: {e}, falling back to template")

        # Try fallback template
        try:
            fallback_result = self._fallback_template(run_type, case_context, question, passages)
            self.logger.info(f"Fallback template used for {run_type}")
            return fallback_result
        except Exception as e:
            self.logger.error(f"Fallback template failed for {run_type}: {type(e).__name__}: {e}")
            raise ModelError(f"All model fallbacks failed: {e}")

    def _build_prompt(
        self,
        run_type: str,
        case_context: dict[str, Any] | None,
        question: str | None,
        passages: list[dict] | None,
    ) -> str:
        """Build the prompt for the LLM based on run type."""
        if run_type == "summary":
            return render_summary_template(case_context or {})
        elif run_type == "explain":
            return render_explain_template(case_context or {})
        elif run_type == "guideline_qa":
            return render_guideline_qa_template(question or "", passages or [], case_context or {})
        else:
            raise ModelError(f"Unknown run_type: {run_type}")

    async def _call_ollama(self, prompt: str, model: str, temperature: float) -> str:
        """Call local Ollama API."""
        import httpx

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            self.logger.info(f"Calling Ollama: model={model}, timeout={self.timeout}s")
            response = await client.post(
                self.ollama_url,
                json={
                    "model": model,
                    "prompt": prompt,
                    "temperature": temperature,
                    "format": "json",
                    "stream": False,
                },
            )
            self.logger.info(f"Ollama response status: {response.status_code}")
            response.raise_for_status()
            data = response.json()
            result = data.get("response", "{}")
            self.logger.info(f"Ollama response received, length: {len(result)}")
            return result

    def _fallback_template(
        self,
        run_type: str,
        case_context: dict[str, Any] | None,
        question: str | None,
        passages: list[dict] | None,
    ) -> dict[str, Any]:
        """Render deterministic fallback template using proper functions."""
        if run_type == "summary":
            return render_fallback_summary(case_context or {})
        elif run_type == "explain":
            return render_fallback_explain(case_context or {})
        elif run_type == "guideline_qa":
            return render_fallback_guideline_qa(question or "", passages or [])
        else:
            raise ModelError(f"Unknown run_type: {run_type}")