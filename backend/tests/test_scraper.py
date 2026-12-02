"""The scraper retries throttling instead of recording the page as lost."""

import importlib.util
from urllib.error import HTTPError

import pytest

from winchat_api.config import REPO_ROOT


def _load_scraper():
    spec = importlib.util.spec_from_file_location(
        "scrape_ask_uwindsor", REPO_ROOT / "scripts" / "scrape_ask_uwindsor.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scraper = _load_scraper()


def _http_error(code: int, retry_after: str | None = None) -> HTTPError:
    headers = {"Retry-After": retry_after} if retry_after else {}
    return HTTPError("https://example.test", code, "error", headers, None)


def _flaky(failures: list[HTTPError]):
    calls = []

    def get(url: str) -> str:
        calls.append(url)
        if failures:
            raise failures.pop(0)
        return "<html></html>"

    return get, calls


def test_429_is_retried_and_slows_the_run_down():
    get, calls = _flaky([_http_error(429), _http_error(429)])
    throttle = scraper.Throttle(1.2)
    slept: list[float] = []

    assert scraper.fetch_with_retry("u", throttle, sleep=slept.append, get=get) == "<html></html>"
    assert len(calls) == 3
    assert slept == [10.0, 20.0]
    assert throttle.delay_s > 1.2


def test_retry_after_header_is_honoured():
    get, _ = _flaky([_http_error(429, retry_after="7")])
    slept: list[float] = []
    scraper.fetch_with_retry("u", scraper.Throttle(1.2), sleep=slept.append, get=get)
    assert slept == [7.0]


def test_a_missing_page_is_not_retried():
    get, calls = _flaky([_http_error(404)])
    with pytest.raises(HTTPError):
        scraper.fetch_with_retry("u", scraper.Throttle(1.2), sleep=lambda _: None, get=get)
    assert len(calls) == 1


def test_gives_up_after_the_attempt_limit():
    get, calls = _flaky([_http_error(503)] * 10)
    with pytest.raises(HTTPError):
        scraper.fetch_with_retry("u", scraper.Throttle(1.2), sleep=lambda _: None, get=get)
    assert len(calls) == scraper.MAX_ATTEMPTS
