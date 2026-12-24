"""The Turkish file of an issue must fit its English file, and every mistake must be explained."""

from __future__ import annotations

import json

import pytest

import validate
from conftest import ROOT, TODAY, brief_issue, errors, full_issue, turkish_words, warnings

FILE = "content/2027-01-05.tr.json"


@pytest.fixture
def words(full) -> dict:
    return turkish_words(full)


@pytest.fixture
def pair(project, full):
    """Check the full issue together with a Turkish file."""
    def check(turkish) -> validate.Report:
        project.add(full)
        project.write(FILE, turkish)
        return project.check()
    return check


# --- Files that must pass -----------------------------------------------------------

def test_a_good_pair_passes_without_a_single_reminder_about_the_translation(pair, words):
    report = pair(words)
    assert errors(report) == "" and FILE not in warnings(report)


def test_a_brief_needs_only_three_fields_in_turkish(project, brief):
    project.add(brief)
    project.add_turkish(turkish_words(brief))
    assert set(turkish_words(brief)) == {"date", "headline", "global_brief"}
    report = project.check()
    assert errors(report) == "" and ".tr.json" not in warnings(report)


def test_the_turkish_example_for_claude_duet_is_as_good_as_a_real_article():
    """Samples get no reminders, so check this one the way a real article is checked."""
    issue, words = (json.loads((ROOT / f"content/samples/2026-12-21{end}").read_text(encoding="utf-8")) for end in (".json", ".tr.json"))
    report = validate.Report()
    assert validate.check_turkish(words, issue, "2026-12-21", "the example", report)
    assert errors(report) == "" and warnings(report) == ""


def test_the_table_and_its_calculation_are_optional(pair, full, words):
    del full["data_table"], words["data_table"]
    assert errors(pair(words)).count("data_table") == 0


# --- Mistakes that stop an issue ----------------------------------------------------------

@pytest.mark.parametrize("change, expected", [
    (lambda words: words.pop("headline"), 'has no "headline"'),
    (lambda words: words.update(sources=[]), "sources"),
    (lambda words: words.update(probability=60), "probability"),
    (lambda words: words.update(date="2027-01-06"), "The file name says 2027-01-05, but the date inside says 2027-01-06."),
    (lambda words: words["global_brief"].pop(), "4 entries"),
    (lambda words: words["analysis"].pop(), "has 2 entries, but the English file has 3."),
    (lambda words: words["analysis"][1].pop("heading"), 'has no "heading", but the English file has one.'),
    (lambda words: words["analysis"][0].update(heading="Yeni Ba\u015fl\u0131k"), 'has a "heading", but the English file has none.'),
    (lambda words: words.pop("data_table"), 'has no "data_table", but the English file has one.'),
    (lambda words: words["data_table"].pop("calculation"), 'has no "calculation", but the English file has one.'),
    (lambda words: words["data_table"]["rows"][0].__setitem__(1, 1201), "is 1201, but the English file has 1200."),
    (lambda words: words["data_table"]["rows"][0].__setitem__(1, "1.200"), "but the English file has 1200."),
    (lambda words: words["data_table"]["rows"][1].__setitem__(2, "yok"), "but the English file has null."),
    (lambda words: words["responses"][0]["paragraphs"].append("Bir tane daha."), "has 2 entries, but the English file has 1."),
    (lambda words: words["scenarios"][0].update(probability=60), "probability"),
    (lambda words: words.update(forecast={"statement": "Kanal a\u00e7\u0131lacak."}), "forecast"),
    (lambda words: words.update(editor_note=""), "editor_note"),
    (lambda words: words.update(headline="iki\nsat\u0131r"), "headline"),
])
def test_a_turkish_file_that_does_not_fit(pair, words, change, expected):
    change(words)
    report = pair(words)
    assert expected in errors(report)
    assert all(finding.file == FILE for finding in report.errors)  # the English file is not blamed


@pytest.mark.parametrize("content", ["[]", '"text"', "7", "null", "{", ""])
def test_a_turkish_file_that_is_something_else(pair, content):
    report = pair(content)
    assert report.errors and all(finding.file == FILE for finding in report.errors)


def test_a_turkish_file_without_its_english_file(project, words):
    project.add_turkish(words)
    report = project.check()
    assert "There is no English file for this issue, 2027-01-05.json." in errors(report)


def test_problems_of_the_english_file_are_reported_only_once(pair, full, words):
    full["global_brief"].pop()
    report = pair(words)
    assert report.errors and all(finding.file == "content/2027-01-05.json" for finding in report.errors)


@pytest.mark.parametrize("name", ["2027-01-05.TR.json", "2027-01-05-tr.json", "2027-1-5.tr.json", "tr.json", "2027-01-05.tr.json.txt"])
def test_a_turkish_file_with_a_wrong_name(project, full, words, name):
    project.add(full)
    project.write(f"content/{name}", words)
    assert "Its Turkish file is 2027-01-05.tr.json." in errors(project.check())


def test_a_wrong_turkish_file_is_never_built(project, full, words):
    from build import BuildProblem
    words["global_brief"].pop()
    project.add(full)
    project.add_turkish(words)
    with pytest.raises(BuildProblem, match="2027-01-05.tr.json"):
        project.build()


# --- Reminders ---------------------------------------------------------------------------------

def test_a_text_that_is_still_in_english(pair, full, words):
    words["key_judgment"] = full["key_judgment"]
    assert "is the same in both files" in warnings(pair(words))


def test_names_may_be_the_same_in_both_languages(pair, words):
    assert words["actions"][0]["actor"] == "Velmora"
    assert "is the same in both files" not in warnings(pair(words))


@pytest.mark.parametrize("english, turkish, reminder", [
    ("It costs 1,200.5 crowns, or 45%.", "Maliyeti 1.200,5 kron, yani %45.", False),
    ("It costs 1,200 crowns.", "Maliyeti 1.300 kron.", True),
    ("Exports fell 16.9% in 2026.", "\u0130hracat 2026'da %19,6 azald\u0131.", True),
    ("Three states signed it.", "Onu 3 devlet imzalad\u0131.", False),  # a small number may be written as a word
    ("It has 40 ships.", "K\u0131rk gemisi var.", True),
])
def test_numbers_that_differ(pair, full, words, english, turkish, reminder):
    full["editor_note"], words["editor_note"] = english, turkish
    assert ("does not have the same numbers in both files" in warnings(pair(words))) == reminder


def test_a_text_that_lost_half_of_its_words(pair, full, words):
    full["editor_note"] = "The authors disagree about the schedule, about the price, and about the reasons that led to this decision."
    words["editor_note"] = "Yazarlar takvim konusunda ayr\u0131l\u0131yor."
    assert "is much shorter than the English text" in warnings(pair(words))


def test_an_old_issue_without_a_turkish_file_gets_only_a_note(project, full):
    project.add(full)
    report = project.check()
    assert "Issues without a Turkish file: 2027-01-05." in report.notes and "Turkish" not in warnings(report)


def test_a_new_issue_without_a_turkish_file_gets_a_reminder(project, full, words):
    project.publish()
    project.add(full)
    assert "This issue has no Turkish file." in warnings(project.check(history=True))
    project.add_turkish(words)
    report = project.check(history=True)
    assert errors(report) == "" and "Turkish file" not in warnings(report)


def test_corrections_and_results_should_have_turkish_texts(project, full):
    project.add(full)
    entry = {"date": "2027-01-08", "issue": "2027-01-05", "what_was_wrong": "The date was wrong.", "what_changed": "We corrected it."}
    result = {"forecast_id": "F-2027-01-05", "outcome": "incorrect", "date_resolved": "2027-01-09",
              "explanation": "It did not happen.", "source_url": "https://news.example/result"}
    project.write("data/corrections.json", [entry])
    project.write("data/forecast_outcomes.json", [result])
    found = warnings(project.check())
    assert '"what_was_wrong_tr"' in found and '"what_changed_tr"' in found and '"explanation_tr"' in found
    project.write("data/corrections.json", [{**entry, "what_was_wrong_tr": "Tarih yanl\u0131\u015ft\u0131.", "what_changed_tr": "D\u00fczelttik."}])
    project.write("data/forecast_outcomes.json", [{**result, "explanation_tr": "Ger\u00e7ekle\u015fmedi."}])
    assert "_tr" not in warnings(project.check())


# --- Changes to a published issue ------------------------------------------------------------------

@pytest.fixture
def published(project, full, words):
    project.add(full)
    project.add_turkish(words)
    project.publish()
    return project


def test_a_turkish_file_can_be_added_later(project, full, words):
    """The first issues were published before the site had a Turkish version."""
    project.add(full)
    project.publish()
    project.add_turkish(words)
    report = project.check(history=True)
    assert errors(report) == "" and "no correction was logged" not in warnings(report)


def test_a_correction_of_the_english_text_only(published, full, words):
    published.add({**full, "editor_note": "The authors agree about the schedule."})
    assert f"If the meaning changed, correct {FILE} too." in warnings(published.check(history=True))
    published.add_turkish({**words, "editor_note": "Yazarlar takvim konusunda ayn\u0131 g\u00f6r\u00fc\u015fte."})
    assert f"correct {FILE} too" not in warnings(published.check(history=True))


def test_a_new_translation_of_a_published_forecast(published, words):
    published.add_turkish({**words, "forecast": "Kanal 30 Haziran 2027'den \u00f6nce a\u00e7\u0131lacak."})
    assert "The Turkish text of a published forecast was changed" in warnings(published.check(history=True))


def test_a_deleted_turkish_file(published):
    (published.root / FILE).unlink()
    report = published.check(history=True)
    assert "The Turkish file of a published issue was deleted." in warnings(report) and errors(report) == ""


# --- What the publisher sees on GitHub ----------------------------------------------------------------

@pytest.mark.parametrize("both", [True, False])
def test_github_shows_a_readable_copy_in_both_languages(project, full, words, monkeypatch, tmp_path, both):
    summary = tmp_path / "summary.md"
    for name, value in {"GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": str(summary), "GITHUB_EVENT_NAME": "pull_request"}.items():
        monkeypatch.setenv(name, value)
    if not both:  # only the Turkish file is new
        project.add(full)
    project.publish()
    project.add(full)
    project.add_turkish(words)
    report, content = validate.run(project.root, links="none", today=TODAY)
    assert errors(report) == ""
    validate.publish_to_github(report, content)
    text = summary.read_text(encoding="utf-8")
    assert ("Velmora Opens a Second Canal" in text) == both and "Velmora \u0130kinci Bir Kanal A\u00e7\u0131yor" in text


def test_every_field_of_a_turkish_file_is_in_the_guide():
    guide = (ROOT / "SCHEMA.md").read_text(encoding="utf-8")
    section = guide.split("## The Turkish file")[1].split("\n## ")[0]
    for issue in (full_issue(), brief_issue()):
        assert [name for name in turkish_words(issue) if f"`{name}`" not in section] == []
