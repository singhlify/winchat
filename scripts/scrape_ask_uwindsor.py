"""One-shot polite scraper for ask.uwindsor.ca (Oracle RightNow knowledge base).

Enumerates every published answer from the site's own sitemap, fetches each
detail page, caches the raw HTML, and extracts clean structured data.

- The sitemap (/ci/sitemap/answers/page/1) is the source of truth, not link crawling or
  a_id enumeration. It lists every answer with a `lastmod` timestamp.
- `a_id` is the primary key. The URL slug is not stable.
- Raw HTML is cached so re-parsing does not re-hit the server.
- `lastmod` is stored so a refresh can re-fetch only changed answers.
- Rate limited to about 1 request/second, with an identifying User-Agent. A 429 widens
  the spacing and is retried with backoff instead of being recorded as a lost page.

Run:  uv run python scripts/scrape_ask_uwindsor.py
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from datetime import UTC, datetime
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError

BASE = "https://ask.uwindsor.ca"
SITEMAP_URL = f"{BASE}/ci/sitemap/answers/page/1"
USER_AGENT = "winchat-learning-scraper/1.0 (personal RAG study project; contact gs130899@gmail.com)"
REQUEST_DELAY_S = 1.2  # be polite: ~1 request/second

# The site answers bursts from CI runners with 429. Back off and retry rather than record a
# failure: a 429 says "slow down", not "this page is gone". Retry-After wins when sent.
RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 5
BACKOFF_BASE_S = 10.0
BACKOFF_MAX_S = 120.0
RETRY_PASS_PAUSE_S = 120

# A scrape that lost pages must never reach the ingest. Downstream, an answer missing from
# the file is indistinguishable from one the university unpublished, so a partial scrape
# would read as a mass deletion. Exit non-zero instead and leave the database alone.
MAX_FAILURE_RATIO = 0.02
MIN_LISTED = 100

OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "ask_uwindsor"
RAW_DIR = OUT_DIR / "raw"
ANSWERS_DIR = OUT_DIR / "answers"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def fetch(url: str) -> str:
    """GET a URL as text with our honest User-Agent."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (trusted host)
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


class Throttle:
    """Spaces requests out, and widens the spacing for the rest of the run after a 429."""

    def __init__(self, delay_s: float) -> None:
        self.delay_s = delay_s

    def wait(self) -> None:
        time.sleep(self.delay_s)

    def slow_down(self) -> None:
        self.delay_s = min(self.delay_s * 1.5, 4.0)


def _retry_after(exc: HTTPError) -> float | None:
    value = exc.headers.get("Retry-After") if exc.headers else None
    if value and value.strip().isdigit():
        return float(value.strip())
    return None


def fetch_with_retry(url: str, throttle: Throttle, sleep=time.sleep, get=None) -> str:
    """fetch(), retrying throttling and server errors with exponential backoff."""
    get = get or fetch
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return get(url)
        except HTTPError as exc:
            if exc.code not in RETRY_STATUSES or attempt == MAX_ATTEMPTS:
                raise
            if exc.code == 429:
                throttle.slow_down()
            wait = _retry_after(exc) or BACKOFF_BASE_S * 2 ** (attempt - 1)
            sleep(min(wait, BACKOFF_MAX_S))
        except (URLError, TimeoutError):
            if attempt == MAX_ATTEMPTS:
                raise
            sleep(min(BACKOFF_BASE_S * 2 ** (attempt - 1), BACKOFF_MAX_S))
    raise AssertionError("unreachable")


class _AnswerTextExtractor(HTMLParser):
    """Capture the inner HTML of <div class="... rn_AnswerText ...">.

    Tracks tag depth so we stop at the matching closing </div>, not the first one.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.capturing = False
        self._depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = dict(attrs).get("class", "") or ""
        if not self.capturing and tag == "div" and "rn_AnswerText" in classes:
            self.capturing = True
            self._depth = 1
            return
        if self.capturing:
            if tag == "div":
                self._depth += 1
            self.parts.append(self.get_starttag_text() or f"<{tag}>")

    def handle_endtag(self, tag: str) -> None:
        if not self.capturing:
            return
        if tag == "div":
            self._depth -= 1
            if self._depth == 0:
                self.capturing = False
                return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self.capturing:
            self.parts.append(data)

    def handle_entityref(self, name: str) -> None:
        if self.capturing:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self.capturing:
            self.parts.append(f"&#{name};")


def _html_to_text(html: str) -> str:
    """Strip tags to readable plain text (block tags -> newlines)."""
    text = re.sub(r"(?i)<br\s*/?>", "\n", html)
    text = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def parse_answer(html: str) -> tuple[str, str, str]:
    """Return (question, answer_html, answer_text) from a detail page."""
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    title = unescape(m.group(1).strip()) if m else ""
    question = re.sub(r"^ask\.UWindsor\s*-\s*", "", title).strip()

    extractor = _AnswerTextExtractor()
    extractor.feed(html)
    answer_html = "".join(extractor.parts).strip()
    answer_text = _html_to_text(answer_html)
    return question, answer_html, answer_text


def parse_sitemap(xml: str) -> list[dict[str, str]]:
    """Return [{a_id, url, lastmod}] for every answer in the sitemap."""
    entries: list[dict[str, str]] = []
    for block in re.findall(r"<url>(.*?)</url>", xml, re.S):
        loc = re.search(r"<loc>(.*?)</loc>", block)
        if not loc:
            continue
        url = unescape(loc.group(1).strip())
        aid = re.search(r"/a_id/(\d+)", url)
        lastmod = re.search(r"<lastmod>(.*?)</lastmod>", block)
        entries.append(
            {
                "a_id": aid.group(1) if aid else "",
                "url": url,
                "lastmod": lastmod.group(1).strip() if lastmod else "",
            }
        )
    return entries


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ANSWERS_DIR.mkdir(parents=True, exist_ok=True)

    throttle = Throttle(REQUEST_DELAY_S)
    print("fetching sitemap>>>", SITEMAP_URL)
    sitemap_xml = fetch_with_retry(SITEMAP_URL, throttle)
    (OUT_DIR / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")
    entries = parse_sitemap(sitemap_xml)
    print("answers listed>>>", len(entries))

    jsonl_path = OUT_DIR / "answers.jsonl"
    records: list[dict[str, str]] = []
    failures: list[dict[str, str]] = []

    def save(entry: dict[str, str], html: str, jsonl) -> str:
        aid = entry["a_id"]
        (RAW_DIR / f"{aid}.html").write_text(html, encoding="utf-8")
        question, answer_html, answer_text = parse_answer(html)
        record = {
            "a_id": aid,
            "question": question,
            "answer_text": answer_text,
            "answer_html": answer_html,
            "url": entry["url"],
            "lastmod": entry["lastmod"],
            "fetched_at": _now_iso(),
        }
        (ANSWERS_DIR / f"{aid}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        jsonl.write(json.dumps(record, ensure_ascii=False) + "\n")
        records.append(record)
        return question

    with jsonl_path.open("w", encoding="utf-8") as jsonl:
        failed_entries: list[dict[str, str]] = []
        for i, entry in enumerate(entries, start=1):
            aid = entry["a_id"]
            canonical = f"{BASE}/app/answers/detail/a_id/{aid}"
            try:
                html = fetch_with_retry(canonical, throttle)
            except (HTTPError, URLError, TimeoutError) as exc:
                print(f"  [{i}/{len(entries)}] a_id={aid} FAILED: {exc}")
                failed_entries.append(entry)
                throttle.wait()
                continue

            question = save(entry, html, jsonl)
            if i % 25 == 0 or i == len(entries):
                print(f"  [{i}/{len(entries)}] a_id={aid} :: {question[:60]}")
            throttle.wait()

        # One more pass after a cool-down. On 2026-12-06 two pages were still throttled
        # after five attempts each, mid-run, and would have fetched fine minutes later.
        if failed_entries:
            print(f"retrying>>> {len(failed_entries)} failed pages after {RETRY_PASS_PAUSE_S}s")
            time.sleep(RETRY_PASS_PAUSE_S)
        for entry in failed_entries:
            aid = entry["a_id"]
            canonical = f"{BASE}/app/answers/detail/a_id/{aid}"
            try:
                html = fetch_with_retry(canonical, throttle)
            except (HTTPError, URLError, TimeoutError) as exc:
                print(f"  retry a_id={aid} FAILED again: {exc}")
                failures.append({"a_id": aid, "url": canonical, "error": str(exc)})
            else:
                save(entry, html, jsonl)
                print(f"  retry a_id={aid} recovered")
            throttle.wait()

    manifest = {
        "source": BASE,
        "sitemap": SITEMAP_URL,
        "scraped_at": _now_iso(),
        "listed": len(entries),
        "saved": len(records),
        "failed": len(failures),
        "failures": failures,
        "files": {
            "raw_html": str(RAW_DIR.relative_to(OUT_DIR.parent.parent)),
            "per_answer_json": str(ANSWERS_DIR.relative_to(OUT_DIR.parent.parent)),
            "combined_jsonl": str(jsonl_path.relative_to(OUT_DIR.parent.parent)),
        },
    }
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("done>>>", f"{len(records)} saved, {len(failures)} failed")
    print("output>>>", OUT_DIR)

    if len(entries) < MIN_LISTED:
        print(
            f"ABORT>>> the sitemap listed only {len(entries)} answers, expected at least"
            f" {MIN_LISTED}. Treating this as a broken sitemap, not a shrunken corpus.",
            file=sys.stderr,
        )
        return 1

    allowed = max(1, int(len(entries) * MAX_FAILURE_RATIO))
    if len(failures) > allowed:
        print(
            f"ABORT>>> {len(failures)} of {len(entries)} pages failed to fetch, cap is"
            f" {allowed}. answers.jsonl is incomplete and must not be ingested."
            f" First few: {', '.join(f['a_id'] for f in failures[:10])}",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
