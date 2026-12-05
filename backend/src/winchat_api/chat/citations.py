"""Rewrites gpt-oss's native citation markers into the [n] form everything else expects.

gpt-oss was trained to cite as 【1】 or 【1†L3-L5】 and slips back into it even when told to
write [1]. The frontend links only [n], so those citations rendered as dead text.
"""

import re

_NATIVE = re.compile(r"【\s*(\d+)[^】]*】")
# Longest unfinished marker worth holding back while streaming, e.g. "【12†L100-L120".
_MAX_PENDING = 32


def normalize_citations(text: str) -> str:
    return _NATIVE.sub(r"[\1]", text)


class StreamingCitationNormalizer:
    """The same rewrite over a token stream, where a marker can arrive split across chunks."""

    def __init__(self) -> None:
        self._pending = ""

    def feed(self, delta: str) -> str:
        text = self._pending + delta
        self._pending = ""
        start = text.rfind("【")
        if start != -1 and "】" not in text[start:] and len(text) - start <= _MAX_PENDING:
            self._pending = text[start:]
            text = text[:start]
        return normalize_citations(text)

    def flush(self) -> str:
        text, self._pending = self._pending, ""
        return normalize_citations(text)
