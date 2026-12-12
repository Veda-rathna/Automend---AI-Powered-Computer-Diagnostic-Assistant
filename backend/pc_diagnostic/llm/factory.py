"""
LLM Provider Factory

Builds the LLM provider chain from environment configuration.

Fallback chain (as documented in the README):
    1. Google Gemini   (when LLM_PROVIDER=gemini and a key is configured)
    2. Local LLaMA     (llama.cpp / LM Studio OpenAI-compatible server)
    3. Offline engine  (handled by the calling view when every provider fails)

Unlike a simple "pick one" factory, the returned provider falls back at
*request* time too: if Gemini is configured but a call fails (quota, network,
invalid key), the same request is retried on the local LLaMA server.
"""

import logging
import os
from typing import Any, Dict, List

from .base import LLMProvider
from .local_llama import DEFAULT_LLAMA_API_BASE, DEFAULT_LLAMA_MODEL_ID, LocalLlamaProvider

logger = logging.getLogger(__name__)


class FallbackLLMProvider(LLMProvider):
    """Tries each provider in order until one returns a completion."""

    def __init__(self, providers: List[LLMProvider]):
        if not providers:
            raise ValueError("At least one LLM provider is required")
        self.providers = providers
        self._last_used = providers[0]

    def complete(self, prompt: str, temperature: float = 0.7, max_tokens: int = 4000) -> Dict[str, Any]:
        errors = []
        for provider in self.providers:
            try:
                result = provider.complete(prompt, temperature=temperature, max_tokens=max_tokens)
                self._last_used = provider
                return result
            except Exception as exc:  # try the next provider
                logger.warning("%s failed: %s", provider.get_provider_name(), exc)
                errors.append(f"{provider.get_provider_name()}: {exc}")
        raise RuntimeError("All LLM providers failed -> " + " | ".join(errors))

    def get_provider_name(self) -> str:
        """Name of the provider that answered the most recent request."""
        return self._last_used.get_provider_name()


def get_llm_provider() -> LLMProvider:
    """
    Return the configured provider chain.

    LLM_PROVIDER:
        "gemini"           -> Gemini, then local LLaMA
        "local" / "llama"  -> local LLaMA only (default)
    """
    provider_name = os.getenv("LLM_PROVIDER", "local").strip().lower()
    providers: List[LLMProvider] = []

    if provider_name == "gemini":
        try:
            from .gemini import GeminiProvider  # imported lazily: SDK is optional

            providers.append(GeminiProvider())
        except Exception as exc:
            logger.warning("Gemini unavailable (%s); using local LLaMA instead", exc)

    providers.append(LocalLlamaProvider())

    if len(providers) == 1:
        return providers[0]
    return FallbackLLMProvider(providers)


def get_provider_info() -> dict:
    """Describe the configured provider without making a network call."""
    provider_name = os.getenv("LLM_PROVIDER", "local").strip().lower()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

    info = {
        "configured_provider": provider_name,
        "available_providers": ["gemini", "local"],
        "fallback_chain": (
            ["Google Gemini", "Local LLaMA", "Offline Engine"]
            if provider_name == "gemini"
            else ["Local LLaMA", "Offline Engine"]
        ),
        "fallback_enabled": True,
    }

    if provider_name == "gemini":
        from .gemini import DEFAULT_GEMINI_MODEL

        info["gemini_model"] = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        info["gemini_configured"] = bool(gemini_key) and not gemini_key.startswith("your_")

    info["llama_api_base"] = os.getenv("LLAMA_API_BASE", DEFAULT_LLAMA_API_BASE)
    info["llama_model_id"] = os.getenv("LLAMA_MODEL_ID", DEFAULT_LLAMA_MODEL_ID)
    return info
