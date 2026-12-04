"""gpt-oss output is cleaned at the boundary: citation markers and typography."""

from winchat_api.chat.normalize import StreamingAnswerNormalizer, normalize_answer


def test_native_markers_become_bracket_citations():
    assert normalize_answer("See the tile【1】 and【3†L4-L9】.") == "See the tile[1] and[3]."


def test_plain_citations_and_other_text_are_untouched():
    text = "Applications close on March 1 [2]. Fees are listed in [the table]."
    assert normalize_answer(text) == text


def test_a_marker_split_across_stream_chunks_is_still_rewritten():
    normalizer = StreamingAnswerNormalizer()
    chunks = ["Click **Manage Classes** ", "【", "1", "†L2", "】 then ", "continue【2】."]
    out = "".join(normalizer.feed(chunk) for chunk in chunks) + normalizer.flush()
    assert out == "Click **Manage Classes** [1] then continue[2]."


def test_an_unclosed_bracket_is_released_rather_than_swallowed():
    normalizer = StreamingAnswerNormalizer()
    out = (
        normalizer.feed("odd 【 text") + normalizer.feed(" that never closes") + normalizer.flush()
    )
    assert out == "odd 【 text that never closes"


def test_non_breaking_hyphens_and_spaces_become_plain():
    """g008 printed the right number as 519\u2011971\u20113650 and failed the exact match."""
    assert (
        normalize_answer("Call 519\u2011971\u20113650,\u202fext\u00a01")
        == "Call 519-971-3650, ext 1"
    )


def test_typography_is_cleaned_while_streaming_too():
    normalizer = StreamingAnswerNormalizer()
    out = normalizer.feed("519\u2011971") + normalizer.feed("\u20113650") + normalizer.flush()
    assert out == "519-971-3650"
