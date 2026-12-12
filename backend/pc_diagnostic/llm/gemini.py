"""
Google Gemini LLM Provider

Implements the LLM provider interface using Google's Gemini API (Google AI Studio).

Uses the current ``google-genai`` SDK. If only the older, deprecated
``google-generativeai`` package is installed it is used instead, so existing
setups keep working.
"""

import logging
import os
from typing import Any, Dict

from .base import LLMProvider

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


class GeminiProvider(LLMProvider):
    """Google Gemini API provider. Requires the GEMINI_API_KEY environment variable."""

    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key or api_key.startswith("your_"):
            raise ValueError(
                "GEMINI_API_KEY is not set. Add your Google AI Studio API key to backend/.env."
            )

        self.model_name = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        self._client = None
        self._legacy_model = None

        try:
            from google import genai  # google-genai (current SDK)

            self._client = genai.Client(api_key=api_key)
            self._sdk = "google-genai"
        except ImportError:
            try:
                import google.generativeai as legacy_genai  # deprecated SDK
            except ImportError as exc:
                raise ImportError(
                    "No Gemini SDK installed. Run: pip install google-genai"
                ) from exc
            legacy_genai.configure(api_key=api_key)
            self._legacy_genai = legacy_genai
            self._legacy_model = legacy_genai.GenerativeModel(self.model_name)
            self._sdk = "google-generativeai"

        logger.info("Gemini provider ready (model=%s, sdk=%s)", self.model_name, self._sdk)

    def complete(self, prompt: str, temperature: float = 0.7, max_tokens: int = 4000) -> Dict[str, Any]:
        try:
            if self._client is not None:
                from google.genai import types

                response = self._client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=temperature,
                        max_output_tokens=max_tokens,
                    ),
                )
            else:
                response = self._legacy_model.generate_content(
                    prompt,
                    generation_config=self._legacy_genai.types.GenerationConfig(
                        temperature=temperature,
                        max_output_tokens=max_tokens,
                    ),
                )
            content = response.text or ""
        except Exception as exc:
            raise RuntimeError(f"Gemini API error: {exc}") from exc

        if not content.strip():
            raise RuntimeError("Gemini returned an empty response")

        usage_meta = getattr(response, "usage_metadata", None)
        finish_reason = "stop"
        candidates = getattr(response, "candidates", None) or []
        if candidates and getattr(candidates[0], "finish_reason", None) is not None:
            finish_reason = str(getattr(candidates[0].finish_reason, "name", candidates[0].finish_reason)).lower()

        return {
            "content": content,
            "model": self.model_name,
            "finish_reason": finish_reason,
            "usage": {
                "prompt_tokens": getattr(usage_meta, "prompt_token_count", 0) or 0,
                "completion_tokens": getattr(usage_meta, "candidates_token_count", 0) or 0,
                "total_tokens": getattr(usage_meta, "total_token_count", 0) or 0,
            },
            "metadata": {
                "provider": self.get_provider_name(),
                "sdk": self._sdk,
                "id": getattr(response, "response_id", "") or "",
                "created": "",
                "object": "chat.completion",
                "system_fingerprint": "",
            },
        }

    def get_provider_name(self) -> str:
        return "Google Gemini"
