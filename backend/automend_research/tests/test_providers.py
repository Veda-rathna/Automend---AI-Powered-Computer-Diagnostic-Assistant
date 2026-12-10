import time

import pytest

from automend_research.providers import (
    AllProvidersFailed, MockLLMProvider, ProviderSpec, ResilientLLM, redact,
)


def chain(*mocks):
    return [ProviderSpec(m.name, (lambda m=m: m), "mock") for m in mocks]


def test_call_time_fallback_records_provider():
    cloud = MockLLMProvider([RuntimeError("500 internal error")], name="cloud")
    local = MockLLMProvider(["ok"], name="local")
    call = ResilientLLM(chain(cloud, local), sleep=lambda s: None).complete("p")
    assert call.provider == "local" and call.fallback_from == ["cloud"]
    assert [a.provider for a in call.attempts] == ["cloud", "local"]


def test_transient_errors_retry_with_bounded_backoff():
    sleeps = []
    m = MockLLMProvider([RuntimeError("429 rate limit"), RuntimeError("429 rate limit"), "fine"], name="cloud")
    call = ResilientLLM(chain(m), max_retries=2, backoff_base_s=1, sleep=sleeps.append).complete("p")
    assert call.content == "fine" and sleeps == [1, 2] and len(call.attempts) == 3


def test_retries_are_bounded_and_failure_raised():
    m = MockLLMProvider([RuntimeError("connection refused")], name="cloud")
    with pytest.raises(AllProvidersFailed) as e:
        ResilientLLM(chain(m), max_retries=1, sleep=lambda s: None).complete("p")
    assert len(e.value.attempts) == 2 and all(a.error_type == "connection" for a in e.value.attempts)


def test_timeout_falls_back():
    slow = MockLLMProvider(["late"], name="slow", delay_s=0.5)
    fast = MockLLMProvider(["fast"], name="fast")
    t0 = time.perf_counter()
    call = ResilientLLM(chain(slow, fast), timeout_s=0.1, max_retries=0, sleep=lambda s: None).complete("p")
    assert call.provider == "fast" and call.attempts[0].error_type == "timeout"
    assert time.perf_counter() - t0 < 0.45


def test_init_failure_falls_back():
    def broken():
        raise ValueError("GEMINI_API_KEY environment variable is not set")
    spec = [ProviderSpec("gemini", broken, "cloud"), ProviderSpec("local", lambda: MockLLMProvider(["x"]), "local")]
    assert ResilientLLM(spec, sleep=lambda s: None).complete("p").provider == "local"


def test_zero_token_counts_are_reported_as_unknown():
    m = MockLLMProvider(["x"], usage={"prompt_tokens": 0, "completion_tokens": 0})
    call = ResilientLLM(chain(m)).complete("p")
    assert call.prompt_tokens is None
    m2 = MockLLMProvider(["x"], usage={"prompt_tokens": 12, "completion_tokens": 3})
    assert ResilientLLM(chain(m2)).complete("p").prompt_tokens == 12


def test_secrets_are_redacted_from_recorded_errors():
    fake = "AIza" + "B" * 35
    m = MockLLMProvider([RuntimeError(f"bad request key={fake}")], name="cloud")
    with pytest.raises(AllProvidersFailed) as e:
        ResilientLLM(chain(m), max_retries=0).complete("p")
    assert fake not in e.value.attempts[0].error and fake not in redact(fake)
