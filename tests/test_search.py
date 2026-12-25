import unicodedata

import pytest

from headingway import Index, TextSource
from headingway.search import tokenize


def found(index, query):
    return [r.chunk.document for r in index.search(query)]


@pytest.mark.parametrize("stored", ["NFC", "NFD"])
@pytest.mark.parametrize("typed", ["NFC", "NFD"])
def test_accents_match_however_they_are_encoded(stored, typed):
    text = unicodedata.normalize(stored, "# A\n\nDie Rückgabe dauert neun Tage.\n")
    index = Index(TextSource({"a.md": text, "b.md": "# B\n\nDie Lieferung.\n"}))
    assert found(index, unicodedata.normalize(typed, "rückgabe")) == ["a.md"]
    assert found(index, unicodedata.normalize(typed, '"RÜCKGABE dauert"')) == ["a.md"]


def test_words_inside_chinese_and_japanese_sentences():
    index = Index(
        TextSource(
            {
                "zh.md": "# 保修\n\n集线器的保修期为三十个月。\n",
                "zh2.md": "# 退款\n\n退款将在九天内支付。\n",
                "ja.md": "# 保証\n\nハブの保証期間は三十か月です。\n",
            }
        )
    )
    assert found(index, "保修期")[0] == "zh.md"
    assert found(index, "退款支付")[0] == "zh2.md"
    assert found(index, "保証期間")[0] == "ja.md"


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("Error ERR_402, naïve Straße", ["error", "err_402", "naïve", "strasse"]),
        ("保修期", ["保修", "修期"]),
        ("水", ["水"]),
        ("BL307的保修 ok", ["bl307", "的保", "保修", "ok"]),
        ("Boxes, policies, classes and APIs", ["box", "policy", "class", "and", "api"]),
        ("한국어 문서", ["한국어", "문서"]),  # Korean separates words with spaces
    ],
)
def test_tokenize(text, words):
    assert tokenize(text) == words


@pytest.mark.parametrize(
    ("one", "many"),
    [("refund", "refunds"), ("policy", "policies"), ("box", "boxes"), ("class", "classes")]
    + [("api", "apis"), ("branch", "branches"), ("page", "pages")]
    + [("cookie", "cookies"), ("cache", "caches"), ("tie", "ties"), ("menu", "menus")],
)
def test_keyword_search_matches_singular_and_plural(one, many):
    index = Index(TextSource({"a.md": f"About {one}.\n", "b.md": f"About {many}.\n"}))
    assert sorted(found(index, one)) == sorted(found(index, many)) == ["a.md", "b.md"]


def test_filler_words_do_not_count():
    index = Index(
        TextSource(
            {
                "a.md": "How do I do this? How can you do that? This is how you do it.\n",
                "b.md": "Cancel an order within two days of the purchase, in the shop.\n",
            }
        )
    )
    assert found(index, "how do I cancel this?") == ["b.md"]
    assert found(index, "how do you do") == ["a.md"]  # nothing else to search for


def test_capitals_are_not_filler_words():
    index = Index(
        TextSource(
            {
                "us.md": "# US\n\nShipping to the US takes five days.\n",
                "eu.md": "# EU\n\nShipping to the EU takes two days.\n",
                "it.md": "# IT\n\nContact IT by phone.\n",
                "hr.md": "# HR\n\nContact HR by mail.\n",
            }
        )
    )
    assert found(index, "How long does shipping to the US take?")[0] == "us.md"
    assert found(index, "How do I contact IT?")[0] == "it.md"


def test_only_the_word_as_typed_can_be_a_filler_word():
    index = Index(TextSource({"a.md": "A lawyer drafts wills.\n", "b.md": "How trusts work.\n"}))
    assert "a.md" in found(index, "How do wills work?")


def test_quoted_filler_words_count():
    index = Index(TextSource({"a.md": "Use `not in` to test.\n", "b.md": "About Python.\n"}))
    assert found(index, 'What does "not in" do in Python?') == ["a.md"]


def test_english_plurals_inside_chinese_and_japanese_text():
    index = Index(TextSource({"a.md": "使用Kubernetes部署。\n", "b.md": "Windows版。\n"}))
    assert found(index, "Kubernetes") == ["a.md"]
    assert found(index, "Windows") == ["b.md"]


def test_quoted_phrases_still_match_exactly():
    index = Index(TextSource({"a.md": "The refund rule.\n", "b.md": "The refunds rule.\n"}))
    assert found(index, '"the refund rule"') == ["a.md"]
