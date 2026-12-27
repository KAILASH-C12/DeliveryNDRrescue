import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx

from app.agents.pii_masker import mask_pii
from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class LLMResult:
    provider: str
    model: str
    text: str
    structured: Optional[Dict[str, Any]]
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    used_real_llm: bool
    error: Optional[str] = None


class LLMService:
    """Provider-independent LLM adapter. Always masks PII before sending prompts externally.

    Never claims a real LLM call happened when falling back to deterministic mode.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def active_provider(self) -> str:
        p = self.settings.llm_provider.strip().lower()
        if p == "openai" and self.settings.openai_api_key:
            return "openai"
        if p == "anthropic" and self.settings.anthropic_api_key:
            return "anthropic"
        if p == "gemini" and self.settings.gemini_api_key:
            return "gemini"
        return "deterministic"

    def polish_or_classify(
        self,
        customer_message: str,
        suggested_reply: str,
        context_summary: Dict[str, Any],
    ) -> LLMResult:
        """Optionally refine reply or return deterministic output faithfully."""
        start = time.monotonic()
        provider = self.active_provider

        if provider == "deterministic":
            return LLMResult(
                provider="deterministic",
                model="rule-engine-v1",
                text=suggested_reply,
                structured=None,
                prompt_tokens=0,
                completion_tokens=0,
                latency_ms=round((time.monotonic() - start) * 1000, 2),
                used_real_llm=False,
            )

        masked_msg, _ = mask_pii(customer_message)
        system_prompt = (
            "You are Dellivery's polite multilingual NDR assistant. "
            "Never promise discounts, refunds, or free delivery. "
            "Never ask for card numbers, UPI PINs, passwords, or OTPs. "
            "Preserve AWB numbers, pincodes, and dates verbatim. "
            'Return strict JSON: {"reply": "<concise reply in customer language>"}'
        )
        user_payload = json.dumps(
            {
                "customer_message_masked": masked_msg,
                "language": context_summary.get("language", "en"),
                "state": context_summary.get("state"),
                "authoritative_reply_draft": suggested_reply,
            },
            ensure_ascii=False,
        )

        try:
            if provider == "openai":
                return self._call_openai(system_prompt, user_payload, suggested_reply, start)
            if provider == "anthropic":
                return self._call_anthropic(system_prompt, user_payload, suggested_reply, start)
            if provider == "gemini":
                return self._call_gemini(system_prompt, user_payload, suggested_reply, start)
        except Exception as exc:
            logger.warning("LLM provider failed; using deterministic fallback", extra={"extra_fields": {"provider": provider, "error": str(exc)}})
            return LLMResult(
                provider="deterministic",
                model="rule-engine-v1-fallback",
                text=suggested_reply,
                structured=None,
                prompt_tokens=0,
                completion_tokens=0,
                latency_ms=round((time.monotonic() - start) * 1000, 2),
                used_real_llm=False,
                error=str(exc),
            )

        return LLMResult(
            provider="deterministic",
            model="rule-engine-v1",
            text=suggested_reply,
            structured=None,
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=round((time.monotonic() - start) * 1000, 2),
            used_real_llm=False,
        )

    def _call_openai(self, system_prompt: str, user_payload: str, fallback: str, start: float) -> LLMResult:
        with httpx.Client(timeout=10.0) as client:
            r = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.openai_api_key}"},
                json={
                    "model": self.settings.openai_model,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_payload},
                    ],
                    "temperature": 0.2,
                },
            )
            r.raise_for_status()
            data = r.json()
        raw = data["choices"][0]["message"]["content"]
        parsed = json.loads(raw)
        usage = data.get("usage") or {}
        return LLMResult(
            provider="openai",
            model=self.settings.openai_model,
            text=str(parsed.get("reply") or fallback),
            structured=parsed,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            latency_ms=round((time.monotonic() - start) * 1000, 2),
            used_real_llm=True,
        )

    def _call_anthropic(self, system_prompt: str, user_payload: str, fallback: str, start: float) -> LLMResult:
        with httpx.Client(timeout=10.0) as client:
            r = client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.settings.anthropic_api_key,
                    "anthropic-version": "2023-06-01",
                },
                json={
                    "model": self.settings.anthropic_model,
                    "max_tokens": 300,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_payload}],
                },
            )
            r.raise_for_status()
            data = r.json()
        raw = data["content"][0]["text"]
        parsed = json.loads(raw)
        usage = data.get("usage") or {}
        return LLMResult(
            provider="anthropic",
            model=self.settings.anthropic_model,
            text=str(parsed.get("reply") or fallback),
            structured=parsed,
            prompt_tokens=int(usage.get("input_tokens", 0)),
            completion_tokens=int(usage.get("output_tokens", 0)),
            latency_ms=round((time.monotonic() - start) * 1000, 2),
            used_real_llm=True,
        )

    def _call_gemini(self, system_prompt: str, user_payload: str, fallback: str, start: float) -> LLMResult:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.settings.gemini_model}:generateContent"
        with httpx.Client(timeout=10.0) as client:
            r = client.post(
                url,
                params={"key": self.settings.gemini_api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": user_payload}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
                },
            )
            r.raise_for_status()
            data = r.json()
        raw = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(raw)
        usage = data.get("usageMetadata") or {}
        return LLMResult(
            provider="gemini",
            model=self.settings.gemini_model,
            text=str(parsed.get("reply") or fallback),
            structured=parsed,
            prompt_tokens=int(usage.get("promptTokenCount", 0)),
            completion_tokens=int(usage.get("candidatesTokenCount", 0)),
            latency_ms=round((time.monotonic() - start) * 1000, 2),
            used_real_llm=True,
        )
