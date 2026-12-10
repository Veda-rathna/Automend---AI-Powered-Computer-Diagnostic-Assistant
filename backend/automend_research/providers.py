"""
Resilient LLM access for research methods.

Wraps the existing ``pc_diagnostic.llm`` providers (unchanged) with:
* an explicit, ordered provider chain (cloud -> local) with CALL-TIME fallback,
* a per-call timeout, bounded retries with exponential backoff for transient errors
  (rate limit / timeout / connection), no retry for other errors,
* a record of every attempt, so the provider that actually answered is known,
* secret redaction in recorded error messages.

The deterministic rule fallback is not a provider: agents switch to the rule engine
when ``AllProvidersFailed`` is raised, and record that switch in ``produced_by``.

No provider is contacted at import time. Nothing is downloaded.
"""

from __future__ import annotations

import concurrent.futures as cf
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Union

_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?i)(api[_-]?key|authorization|bearer)\s*[=:]\s*\S+"),
    re.compile(r"(?i)key=[0-9A-Za-z_\-]{16,}"),
]


def redact(text: str) -> str:
    for p in _SECRET_PATTERNS:
        text = p.sub("[REDACTED]", text)
    return text[:500]


def classify_error(exc: BaseException) -> str:
    msg = str(exc).lower()
    if isinstance(exc, (TimeoutError, cf.TimeoutError)) or "timeout" in msg or "timed out" in msg:
        return "timeout"
    if "429" in msg or "rate limit" in msg or "quota" in msg or "resource_exhausted" in msg:
        return "rate_limit"
    if "connect" in msg or "connection" in msg or "unavailable" in msg or "503" in msg:
        return "connection"
    return "error"


TRANSIENT = {"timeout", "rate_limit", "connection"}


class MockLLMProvider:
    """Scripted provider for deterministic tests. Never used for reported results.

    ``responses`` items are strings (returned), exceptions (raised) or callables
    taking the prompt. The last item repeats when the script is exhausted.
    """

    def __init__(self, responses: Sequence[Union[str, BaseException, Callable[[str], str]]],
                 name: str = "mock", model: str = "mock-model", delay_s: float = 0.0,
                 usage: Optional[Dict[str, int]] = None):
        self.responses = list(responses)
        self.name, self.model, self.delay_s = name, model, delay_s
        self.usage = usage
        self.calls: List[str] = []

    def get_provider_name(self) -> str:
        return self.name

    def complete(self, prompt: str, temperature: float = 0.0, max_tokens: int = 2000) -> Dict[str, Any]:
        self.calls.append(prompt)
        if self.delay_s:
            time.sleep(self.delay_s)
        item = self.responses[min(len(self.calls) - 1, len(self.responses) - 1)]
        if isinstance(item, BaseException):
            raise item
        content = item(prompt) if callable(item) else item
        return {"content": content, "model": self.model, "finish_reason": "stop",
                "usage": dict(self.usage) if self.usage else {}, "metadata": {"provider": self.name}}


@dataclass
class ProviderSpec:
    name: str                       # "gemini" | "local_llama" | "mock" ...
    factory: Callable[[], Any]      # returns an object with complete()/get_provider_name()
    kind: str = "cloud"             # "cloud" | "local" | "mock"


@dataclass
class Attempt:
    provider: str
    attempt: int
    ok: bool
    latency_ms: float
    error_type: str = ""
    error: str = ""


@dataclass
class LLMCall:
    content: str
    provider: str
    provider_kind: str
    model: str
    latency_ms: float                   # successful call only
    total_latency_ms: float             # including failed attempts and backoff
    attempts: List[Attempt] = field(default_factory=list)
    fallback_from: List[str] = field(default_factory=list)
    prompt_tokens: Optional[int] = None  # None = not reported by provider
    completion_tokens: Optional[int] = None


class AllProvidersFailed(RuntimeError):
    def __init__(self, attempts: List[Attempt]):
        self.attempts = attempts
        super().__init__("all LLM providers failed: " +
                         "; ".join(f"{a.provider}#{a.attempt}:{a.error_type}" for a in attempts))


class ResilientLLM:
    def __init__(self, chain: Sequence[ProviderSpec], timeout_s: float = 60.0, max_retries: int = 2,
                 backoff_base_s: float = 1.0, backoff_max_s: float = 8.0,
                 temperature: float = 0.0, max_tokens: int = 2000,
                 sleep: Callable[[float], None] = time.sleep):
        if not chain:
            raise ValueError("provider chain is empty")
        self.chain = list(chain)
        self.timeout_s, self.max_retries = timeout_s, max_retries
        self.backoff_base_s, self.backoff_max_s = backoff_base_s, backoff_max_s
        self.temperature, self.max_tokens = temperature, max_tokens
        self._sleep = sleep
        self._instances: Dict[str, Any] = {}
        self.availability: Dict[str, Dict[str, int]] = {s.name: {"ok": 0, "fail": 0} for s in chain}
        # One shared worker pool; a timed-out call keeps running in its thread (Python
        # cannot kill threads) but its result is ignored. Documented limitation.
        self._pool = cf.ThreadPoolExecutor(max_workers=4, thread_name_prefix="llm")

    def _instance(self, spec: ProviderSpec):
        if spec.name not in self._instances:
            self._instances[spec.name] = spec.factory()
        return self._instances[spec.name]

    def complete(self, prompt: str) -> LLMCall:
        attempts: List[Attempt] = []
        failed: List[str] = []
        start = time.perf_counter()
        for spec in self.chain:
            for attempt in range(1, self.max_retries + 2):
                t0 = time.perf_counter()
                try:
                    inst = self._instance(spec)
                    fut = self._pool.submit(inst.complete, prompt, self.temperature, self.max_tokens)
                    res = fut.result(timeout=self.timeout_s)
                    content = (res or {}).get("content") or ""
                    if not content.strip():
                        raise RuntimeError("empty response")
                except Exception as exc:  # noqa: BLE001 - recorded, never swallowed silently
                    etype = classify_error(exc)
                    attempts.append(Attempt(spec.name, attempt, False,
                                            round((time.perf_counter() - t0) * 1000, 2), etype, redact(str(exc))))
                    self.availability[spec.name]["fail"] += 1
                    if etype in TRANSIENT and attempt <= self.max_retries:
                        self._sleep(min(self.backoff_max_s, self.backoff_base_s * 2 ** (attempt - 1)))
                        continue
                    break
                lat = round((time.perf_counter() - t0) * 1000, 2)
                attempts.append(Attempt(spec.name, attempt, True, lat))
                self.availability[spec.name]["ok"] += 1
                usage = res.get("usage") or {}
                pt, ct = usage.get("prompt_tokens"), usage.get("completion_tokens")
                # The legacy Gemini provider hard-codes 0 tokens; treat 0/0 as "not reported".
                if not pt and not ct:
                    pt = ct = None
                return LLMCall(content, spec.name, spec.kind, str(res.get("model", "")), lat,
                               round((time.perf_counter() - start) * 1000, 2), attempts, failed, pt, ct)
            failed.append(spec.name)
        raise AllProvidersFailed(attempts)


def default_chain_from_env() -> List[ProviderSpec]:
    """Build the chain from environment variables (no network contact here).

    RESEARCH_LLM_CHAIN=gemini,local   (default: gemini,local)
    """
    names = [n.strip() for n in os.getenv("RESEARCH_LLM_CHAIN", "gemini,local").split(",") if n.strip()]
    chain: List[ProviderSpec] = []
    for n in names:
        if n == "gemini":
            def _g():
                from pc_diagnostic.llm.gemini import GeminiProvider
                return GeminiProvider()
            chain.append(ProviderSpec("gemini", _g, "cloud"))
        elif n in ("local", "local_llama"):
            def _l():
                from pc_diagnostic.llm.local_llama import LocalLlamaProvider
                return LocalLlamaProvider()
            chain.append(ProviderSpec("local_llama", _l, "local"))
        else:
            raise ValueError(f"unknown provider in RESEARCH_LLM_CHAIN: {n}")
    return chain
