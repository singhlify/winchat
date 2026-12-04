"""Rate-limit retry. Waits the interval the provider reports rather than guessing a backoff."""

import asyncio
import logging
import random
import re
import time
from collections.abc import Awaitable, Callable

from groq import RateLimitError

from winchat_api.provider_budget import spend

logger = logging.getLogger(__name__)

# Groq writes waits as "7.5s", "14m52.512s" or "1h2m3s". Only seconds used to parse, so a
# daily-quota 429 asking for fifteen minutes read as "no hint" and was retried on a short
# backoff until the whole budget was gone, call after call.
_DELAY_IN_MESSAGE = re.compile(
    r"try again in (?:(?P<h>[0-9.]+)h)?(?:(?P<m>[0-9.]+)m(?!s))?(?:(?P<s>[0-9.]+)s)?",
    re.IGNORECASE,
)


def suggested_delay(error: RateLimitError) -> float | None:
    """The wait the server asked for, from the header first and the message second."""
    response = getattr(error, "response", None)
    header = getattr(response, "headers", {}) or {}
    raw = header.get("retry-after")
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass

    match = _DELAY_IN_MESSAGE.search(str(error))
    if match and any(match.group(unit) for unit in "hms"):
        hours, minutes, seconds = (float(match.group(unit) or 0) for unit in "hms")
        return hours * 3600 + minutes * 60 + seconds
    return None


def is_daily_quota(error: RateLimitError) -> bool:
    """Groq names the exhausted limit: "tokens per day (TPD)" or "requests per day (RPD)"."""
    text = str(error).lower()
    return "per day" in text or "(tpd)" in text or "(rpd)" in text


async def with_rate_limit_retry[T](
    call: Callable[[], Awaitable[T]], *, budget_s: float = 20.0, label: str = "call"
) -> T:
    """Retry rate limits until `budget_s` is spent. A time budget rather than an attempt count,
    because callers differ: a user waits seconds, an offline suite can wait minutes.
    """
    deadline = time.monotonic() + budget_s
    attempt = 0

    while True:
        attempt += 1
        spend(label)
        try:
            return await call()
        except RateLimitError as exc:
            # A daily quota does not come back within a run. Waiting out "try again in 12m"
            # buys one call, the next call hits the same wall, and an eval spends its whole
            # timeout that way. Fail at once and let the caller report it.
            if is_daily_quota(exc):
                logger.warning("%s hit a daily token quota, not retrying", label)
                raise
            # Jitter matters: without it every concurrent worker wakes at the same instant
            # and re-exhausts the budget together.
            # A wait longer than what is left of the budget fails now rather than retrying
            # on a short backoff the server has already said will not work.
            delay = (suggested_delay(exc) or min(2.0**attempt, 30.0)) + random.uniform(0.25, 1.5)
            if time.monotonic() + delay > deadline:
                logger.warning("%s rate-limited and out of retry budget (%.0fs)", label, budget_s)
                raise
            logger.info("%s rate-limited (attempt %d), waiting %.1fs", label, attempt, delay)
            await asyncio.sleep(delay)
