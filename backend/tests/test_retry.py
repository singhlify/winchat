"""Rate-limit waits are read from the provider's message, including minute-long ones."""

import httpx
import pytest
from groq import RateLimitError

from winchat_api.llm import retry


def _rate_limit(message: str, headers: dict | None = None) -> RateLimitError:
    request = httpx.Request("POST", "https://groq.test")
    response = httpx.Response(429, request=request, headers=headers or {})
    return RateLimitError(message, response=response, body=None)


@pytest.mark.parametrize(
    ("message", "seconds"),
    [
        ("Please try again in 7.5s.", 7.5),
        ("Please try again in 14m52.512s. Need more tokens?", 892.512),
        ("Please try again in 1h2m3s", 3723.0),
        ("Please try again in 250ms", None),
        ("no hint at all", None),
    ],
)
def test_the_wait_is_parsed_in_every_unit_groq_uses(message, seconds):
    delay = retry.suggested_delay(_rate_limit(message))
    assert delay == (pytest.approx(seconds) if seconds is not None else None)


def test_the_retry_after_header_wins():
    assert retry.suggested_delay(_rate_limit("try again in 9s", {"retry-after": "3"})) == 3.0


async def test_a_daily_limit_fails_at_once_instead_of_burning_the_budget(monkeypatch):
    slept: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(retry.asyncio, "sleep", fake_sleep)
    calls = 0

    async def call():
        nonlocal calls
        calls += 1
        raise _rate_limit("Limit reached on tokens per day (TPD). Please try again in 14m52s.")

    with pytest.raises(RateLimitError):
        await retry.with_rate_limit_retry(call, budget_s=60.0)
    assert calls == 1
    assert slept == []


async def test_a_daily_quota_is_not_waited_out_even_inside_the_budget(monkeypatch):
    """Eval run 47304560487 waited out 12-minute TPD waits until the job timed out."""
    slept: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(retry.asyncio, "sleep", fake_sleep)
    calls = 0

    async def call():
        nonlocal calls
        calls += 1
        raise _rate_limit("Rate limit reached on tokens per day (TPD). Please try again in 12m44s.")

    with pytest.raises(RateLimitError):
        await retry.with_rate_limit_retry(call, budget_s=900.0)
    assert calls == 1
    assert slept == []


def test_a_per_minute_limit_is_still_retryable():
    error = _rate_limit("Rate limit reached on tokens per minute (TPM). Please try again in 7s.")
    assert not retry.is_daily_quota(error)
