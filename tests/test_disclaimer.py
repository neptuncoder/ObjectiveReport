"""The disclaimer protects the publisher, so it must be complete, and nobody may miss it."""

from __future__ import annotations

import re

import pytest

import build
from conftest import ROOT
from languages import load_words

BASE = "/some-repo"
WORDS = load_words()


def turkish(start: str) -> str:
    """The Turkish text for the English one that starts with these words."""
    return next(text for english, text in WORDS.items() if english.startswith(start))


def shown(text: str) -> str:
    """A text the way a reader sees it."""
    return " ".join(build.print_style(re.sub("<[^>]+>", "", text)).split())


@pytest.mark.parametrize("name", ["live", "samples"])
def test_every_article_ends_with_the_short_disclaimer(sites, name):
    """Full issues and briefs, in both languages, translated or not."""
    articles = [path for path in sites[name].paths() if "issues/" in path]
    assert len(articles) >= 14
    for path in articles:
        page, is_turkish = sites[name].page(path), path.startswith("tr/")
        part = page.all("section")[-1]
        assert part.one("h2").text == (WORDS["Disclaimer"] if is_turkish else "Disclaimer"), path
        for words in (("yaln\u0131zca bilgilendirme amac\u0131yla", "sorumlu tutulamaz") if is_turkish else
                      ("provided for informational purposes only", "shall not be held liable for any damages")):
            assert words in part.text, path
        assert part.one("a").attrs["href"] == f"{BASE}/{'tr/' if is_turkish else ''}disclaimer/"


def test_every_page_leads_to_the_full_disclaimer(sites):
    for name in ("live", "samples", "empty"):
        for path in sites[name].paths():
            folder = "tr/" if path.startswith("tr/") else ""
            links = [link.attrs["href"] for link in sites[name].page(path).one("footer").all("a")]
            assert f"{BASE}/{folder}disclaimer/" in links, path


@pytest.mark.parametrize("point, sentence", [
    ("only information", "This content is provided for informational purposes only."),
    ("no advice", "Nothing on this site is legal, financial, investment, tax, medical, security, or any other kind of professional advice."),
    ("written by AI", "AI can misread a source, leave out something important, or present a false statement convincingly."),
    ("no guarantee", "We do not guarantee, expressly or by implication, that it is accurate, complete, current, or suitable for any purpose."),
    ("no liability", "To the fullest extent permitted by law, the author shall not be held liable for any damages arising from the use of this content."),
    ("every kind of damage", "This includes direct, indirect, incidental, special, and consequential damages"),
    ("the risk of the reader", "You alone are responsible for how you use the content."),
    ("forecasts", "Forecasts and scenarios are estimates, not promises or facts."),
    ("accusations", "It does not claim that the accusation is true. Everyone is presumed innocent until a court finds otherwise."),
    ("whose views", "They are not the personal views of the person who runs this site"),
    ("other websites", "The articles link to websites that we do not control."),
    ("corrections", "A correction is not an admission of liability."),
    ("two languages", "If the two versions differ, the English version applies."),
    ("the rest stays valid", "If one part of this statement is not valid under the law that applies to you, the other parts stay valid."),
])
def test_the_disclaimer_covers_every_point(sites, point, sentence):
    assert sentence in sites["live"].page("disclaimer/").one("main").text, point


def test_the_turkish_disclaimer_says_the_same(sites):
    """Every paragraph of the English page has its Turkish paragraph, in the same place."""
    english, other = (sites["live"].page(path).one("main") for path in ("disclaimer/", "tr/disclaimer/"))
    assert [item.tag for item in english.everything()] == [item.tag for item in other.everything()]
    assert len(english.all("h2")) >= 14
    for start in ("The content on this site is provided", "Nothing on this site is legal", "<strong>To the fullest extent",
                  "This includes direct", "Statements about people", "If one part of this statement"):
        assert shown(turkish(start)) in other.text, start


def test_the_footer_says_that_ai_writes_and_that_nobody_is_liable(sites):
    """European rules ask for the first sentence on every page that informs the public with AI texts."""
    start = "AI models write every analysis on this site. The content is for information only"
    texts = {"en-US": next(text for text in WORDS if text.startswith(start)), "tr": turkish(start)}
    for path in sites["live"].paths():
        page = sites["live"].page(path)
        assert shown(texts[page.language]) in page.one("footer").text, path


def test_an_article_itself_does_not_repeat_that_ai_wrote_it(sites):
    """The About page, the disclaimer, and the foot of every page say it. The article shows only its sources."""
    for path in (path for path in sites["live"].paths() if "issues/" in path):
        text = sites["live"].page(path).one("main").text
        assert not re.search(r"\bAI\b|artificial|yapay zek|sources listed below", text), path
        assert sites["live"].page(path).all("sup", cls="cites"), path


def test_no_page_says_that_a_person_reviews_or_approves_anything(sites):
    claims = (r"\b(person|human|editor|publisher|we)\b[^.]{0,40}\b(review|approve)|(review|approv)\w*[^.]{0,40}\b(person|human|editor|publisher)\b"
              r"|\b(insan|ki\u015fi|edit\u00f6r|yay\u0131nc\u0131)[^.]{0,60}(incele|onayla|denetle)")
    exception = {  # it tells readers not to rely on any such check
        "en-US": "Do not assume that a person has checked, corrected, or approved any of it.",
        "tr": next(sentence for sentence in re.split(r"(?<=\.) ", turkish("AI models write every article, every forecast")) if "varsaymay\u0131n" in sentence)}
    for name in ("live", "empty"):
        for path in sites[name].paths():
            page = sites[name].page(path)
            text = page.text.replace(shown(exception[page.language]), "")
            assert not re.search(claims, text, re.IGNORECASE), (path, re.search(claims, text, re.IGNORECASE))


def test_the_writers_are_told_to_be_fair():
    rules = (ROOT / "EDITORIAL.md").read_text(encoding="utf-8")
    assert "## Fairness and legal safety" in rules and "Report an accusation only as what a named source says." in rules
    assert "Never advise readers to buy, sell, or hold anything." in rules
    assert "Fairness and legal safety" in (ROOT / "DUET.md").read_text(encoding="utf-8")
