"""Taking an article down: its text leaves the site, a short notice stays, and the forecast stays in the record."""

from __future__ import annotations

import json
import re

import pytest

import build
from conftest import ROOT, brief_issue, errors, full_issue, turkish_words, warnings, with_text_added, withdrawn
from languages import with_words
from reading_copy import reading_copy

DAY = "2027-01-05"
PAGE = f"issues/{DAY}/"


def take_down(project, issue: dict, **fields) -> dict:
    gone = withdrawn(issue, **fields)
    project.add(gone)
    project.add_turkish(turkish_words(gone))
    return gone


@pytest.fixture
def published(project, full):
    """Two articles are online. Every text of the newer one has the word Zebra, except its forecast."""
    for issue in (full_issue("2027-01-04"), full):
        project.add(issue)
        project.add_turkish(turkish_words(issue))
    project.add({**with_text_added(full, " Zebra"), "forecast": full["forecast"]})
    project.add_turkish({**with_text_added(turkish_words(full), " Zebra"), "forecast": turkish_words(full)["forecast"]})
    project.publish()
    return project


def files_with(site, word: str) -> list[str]:
    files = [file for file in site.folder.rglob("*") if file.suffix in (".html", ".xml")]
    return sorted(file.relative_to(site.folder).as_posix() for file in files if word in file.read_text(encoding="utf-8"))


# --- What readers see -------------------------------------------------------------

def test_nothing_of_the_article_is_left_on_the_site(published, full):
    assert len(files_with(published.build(), "Zebra")) > 10
    take_down(published, full)
    assert files_with(published.build(), "Zebra") == []


def test_only_the_record_and_the_log_still_lead_to_the_notice(published, full):
    take_down(published, full)
    site = published.build()
    places = {name.removesuffix("index.html") for name in files_with(site, PAGE)}
    ours = {PAGE, "forecasts/", "models/model-a/", "corrections/"}
    assert places == ours | {f"tr/{place}" for place in ours}  # so not the feed, the sitemap, the archive, or a topic
    assert "/issues/2027-01-04/" in site.page("").one("article", cls="lead-story").one("h2").one("a").attrs["href"]  # the day before


def test_the_notice(published, full):
    take_down(published, full)
    site = published.build()
    english, turkish = site.page(PAGE), site.page(f"tr/{PAGE}")
    for page, words in ((english, ["Withdrawn Article", "January 5, 2027", "We took this article down on January 10, 2027.",
                                   "A reader disputed a figure.", "The canal will open after June 30, 2027."]),
                        (turkish, ["Yayından Kaldırılan Makale", "5 Ocak 2027", "Bu makaleyi 10 Ocak 2027 tarihinde yayından kaldırdık.",
                                   "Bir okur bir rakama itiraz etti.", "Kanal 30 Haziran 2027’den sonra açılacak."])):
        assert [text for text in words if text not in page.one("main").text] == []
        assert page.by_id("forecast") is not None  # links from the forecast record lead here
        assert [tag.attrs["content"] for tag in page.all("meta") if tag.attrs.get("name") == "robots"] == ["noindex"]


def test_a_brief_leaves_a_notice_without_a_forecast(project):
    take_down(project, brief_issue(DAY))
    page = project.build().page(PAGE)
    assert page.one("h1").text == "Withdrawn Article" and page.by_id("forecast") is None


def test_the_site_works_when_no_other_article_is_left(project, full):
    take_down(project, full)
    site = project.build()
    assert PAGE not in site.file("").read_text(encoding="utf-8") and "1 forecast" in site.page("models/model-a/").text


def test_the_home_page_does_not_say_that_no_forecast_is_open(project, full):
    project.add(brief_issue("2027-01-07"))
    project.add(withdrawn(full))
    page = project.build().page("")
    assert page.by_id("open-forecasts") is not None and "No forecasts are open" not in page.text
    assert "The canal will open after June 30, 2027." not in page.text  # it is only in the record


def test_the_corrections_log_mentions_it(published, full):
    take_down(published, full)
    entry = published.build().page("corrections/").one("ol", cls="log").one("li").text
    assert [text for text in ("January 10, 2027", "The article of January 5, 2027", "A reader disputed a figure.",
                              "We took the article down.") if text not in entry] == []


def test_without_a_turkish_file_the_notice_is_in_english(project, full):
    project.add(withdrawn(full))
    page = project.build().page(f"tr/{PAGE}")
    assert "Yayından Kaldırılan Makale" in page.text and page.one("p", cls="big-text").one("span").attrs["lang"] == "en"


# --- The forecast --------------------------------------------------------------------

def test_the_forecast_stays_in_the_record(published, full):
    published.write("data/forecast_outcomes.json", [
        {"forecast_id": f"F-{DAY}", "outcome": "incorrect", "date_resolved": "2027-01-09", "explanation": "It opened early.",
         "explanation_tr": "Kanal erken açıldı.", "source_url": "https://news.example/result"}])
    take_down(published, full)
    rows = published.build().page("forecasts/").all("li", cls="forecast-row")
    assert [row.attrs["data-forecast"] for row in rows] == ["incorrect", "open"]


def test_a_statement_that_is_the_problem_can_go_too(published, full):
    gone = withdrawn(full)
    del gone["forecast"]["statement"]
    published.add(gone)
    published.add_turkish(turkish_words(gone))
    report = published.check(history=True)
    assert errors(report) == "" and f"The statement of the published forecast F-{DAY} was taken down" in warnings(report)
    site = published.build()
    for path, words in ((PAGE, build.NO_STATEMENT), (f"tr/{PAGE}", "Bu tahminin metni, makalesiyle birlikte yayından kaldırıldı.")):
        assert words in site.page(path).text and "2027-06-30" in site.file(path).read_text(encoding="utf-8")


@pytest.mark.parametrize("field, value", [("probability", 90), ("deadline", "2027-12-31"), ("statement", "Something else."), ("id", "F-NEW")])
def test_nothing_else_about_the_forecast_may_change(published, full, field, value):
    gone = withdrawn(full)
    gone["forecast"][field] = value
    published.add(gone)
    assert "Published forecasts are permanent." in errors(published.check(history=True))


def test_leaving_the_forecast_out_is_refused(published, full):
    gone = withdrawn(full)
    del gone["forecast"]
    published.add(gone)
    assert f"The published forecast F-{DAY} was removed" in errors(published.check(history=True))


# --- The check ---------------------------------------------------------------------------

def test_taking_an_article_down_passes_the_check(published, full):
    take_down(published, full)
    report = published.check(history=True)
    assert errors(report) == "" and [str(finding) for finding in report.warnings if DAY in finding.file] == []
    assert f"The article of {DAY} is withdrawn." in " ".join(report.notes)


def test_a_deleted_file_is_refused_with_a_better_way(published):
    (published.root / f"content/{DAY}.json").unlink()
    assert "SCHEMA.md explains how to take an article down." in errors(published.check(history=True))


def test_the_turkish_text_must_go_too(published, full):
    published.add(withdrawn(full))
    report = published.check()
    assert len(report.errors) == 1 and "this file still has its Turkish text" in errors(report)


@pytest.mark.parametrize("change, expected", [
    ({"withdrawn_on": "2027-01-04"}, "before its own date (2027-01-05)"),
    ({"withdrawn_on": "2027-02-01"}, 'The date in "withdrawn_on", 2027-02-01, is in the future.'),
    ({"withdrawn_on": None}, '"withdrawn_on"'),
    ({"reason": " "}, '"reason" is empty.'),
    ({"headline": "Velmora Opens a Second Canal"}, 'has an unknown field, "headline"'),
    ({"lead_model": None}, '"lead_model"'),
])
def test_mistakes_are_explained(project, full, change, expected):
    project.add({**withdrawn(full), **change})
    assert expected in errors(project.check())


def test_a_forecast_needs_its_author(project, full):
    gone = withdrawn(full)
    del gone["lead_model"]
    project.add(gone)
    assert "The forecast has no author." in errors(project.check())


def test_the_copy_on_github(full):
    gone = withdrawn(full)
    assert "The article of 2027-01-05 is withdrawn" in reading_copy(gone) and "A reader disputed a figure" in reading_copy(gone)
    assert "Bir okur bir rakama itiraz etti" in reading_copy(with_words(gone, turkish_words(gone)))
    del gone["forecast"]["statement"]
    assert "The statement was taken down too." in reading_copy(gone)


# --- The guides ----------------------------------------------------------------------------

def test_the_example_in_the_guide_works(project):
    section = (ROOT / "SCHEMA.md").read_text(encoding="utf-8").split("## A withdrawn issue")[1].split("\n## ")[0]
    example = json.loads(re.search(r"```json\n(.*?)```", section, re.DOTALL)[1])
    project.add(example)
    assert errors(project.check()) == "" and [name for name in example if f"`{name}`" not in section and f'"{name}"' not in section] == []


def test_claude_duet_knows_how_and_when():
    guide = (ROOT / "DUET.md").read_text(encoding="utf-8").split("## Take an article down")[1]
    assert "Do this only when the publisher asks for it in your chat." in guide and '"A withdrawn issue"' in guide
    assert "### Take an article down" in (ROOT / "README.md").read_text(encoding="utf-8")
