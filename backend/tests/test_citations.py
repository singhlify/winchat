"""gpt-oss's native citation markers are rewritten to the [n] form the frontend links."""

from winchat_api.chat.citations import StreamingCitationNormalizer, normalize_citations


def test_native_markers_become_bracket_citations():
    assert normalize_citations("See the tile【1】 and【3†L4-L9】.") == "See the tile[1] and[3]."


def test_plain_citations_and_other_text_are_untouched():
    text = "Applications close on March 1 [2]. Fees are listed in [the table]."
    assert normalize_citations(text) == text


def test_a_marker_split_across_stream_chunks_is_still_rewritten():
    normalizer = StreamingCitationNormalizer()
    chunks = ["Click **Manage Classes** ", "【", "1", "†L2", "】 then ", "continue【2】."]
    out = "".join(normalizer.feed(chunk) for chunk in chunks) + normalizer.flush()
    assert out == "Click **Manage Classes** [1] then continue[2]."


def test_an_unclosed_bracket_is_released_rather_than_swallowed():
    normalizer = StreamingCitationNormalizer()
    out = (
        normalizer.feed("odd 【 text") + normalizer.feed(" that never closes") + normalizer.flush()
    )
    assert out == "odd 【 text that never closes"
