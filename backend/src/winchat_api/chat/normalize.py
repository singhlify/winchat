"""Cleans gpt-oss output at the boundary, before the UI, history or evals see it.

- Citations: gpt-oss was trained to cite as 【1】 or 【1†L3-L5】 and slips back into it even
  when told to write [1]. The frontend links only [n], so those rendered as dead text.
- Typography: it writes phone numbers and compounds with non-breaking hyphens (U+2011)
  and narrow no-break spaces. They look right but break copy-paste, tel: links and any
  exact-match check: "519‑971‑3650" is not "519-971-3650".
"""

import re

_NATIVE = re.compile(r"【\s*(\d+)[^】]*】")
# Longest unfinished marker worth holding back while streaming, e.g. "【12†L100-L120".
_MAX_PENDING = 32


_TYPOGRAPHY = str.maketrans({"\u2011": "-", "\u00a0": " ", "\u202f": " "})


def normalize_answer(text: str) -> str:
    return _NATIVE.sub(r"[\1]", text.translate(_TYPOGRAPHY))


class StreamingAnswerNormalizer:
    """The same cleanup over a token stream, where a marker can arrive split across chunks."""

    def __init__(self) -> None:
        self._pending = ""

    def feed(self, delta: str) -> str:
        text = self._pending + delta
        self._pending = ""
        start = text.rfind("【")
        if start != -1 and "】" not in text[start:] and len(text) - start <= _MAX_PENDING:
            self._pending = text[start:]
            text = text[:start]
        return normalize_answer(text)

    def flush(self) -> str:
        text, self._pending = self._pending, ""
        return normalize_answer(text)
