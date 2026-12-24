"""Words that no article may contain. The list is in config.yaml, and the check stops an issue that has one of them."""

from __future__ import annotations

import pytest

import validate
from common import load_config
from conftest import ROOT, TODAY, errors, full_issue, turkish_words

WORDS = load_config(ROOT).off_limits


@pytest.fixture
def strict(project):
    """A project with the real list of words."""
    config = project.root / "config.yaml"
    config.write_text(config.read_text(encoding="utf-8") + f'off_limits: "{WORDS}"\n', encoding="utf-8")
    return project


def check(project, **options) -> str:
    return errors(project.check(history=True, **options))


def test_the_rule_is_in_every_guide():
    assert {"Turkey", "Türkiye", "Turkish"} <= set(load_config(ROOT).off_limits_words)
    assert "Leave Turkey out completely" in (ROOT / "EDITORIAL.md").read_text(encoding="utf-8")
    assert "Never write about Turkey" in (ROOT / "DUET.md").read_text(encoding="utf-8")


def test_the_published_issues_follow_the_rule():
    report, content = validate.run(ROOT, links="none", history=False, today=TODAY)
    validate.check_off_limits(content, load_config(ROOT).off_limits_words, None, report)
    assert content.issues and errors(report) == ""


@pytest.mark.parametrize("text, word", [
    ("The talks took place in Ankara.", "Ankara"),
    ("Turkey's position did not change.", "Turkey"),
    ("A non-Turkish company won the contract.", "Turkish"),
    ("The T\u00fcrkiye\u2019s delegation left early.", "T\u00fcrkiye"),
    ("The Tu\u0308rkiye desk said nothing.", "T\u00fcrkiye"),  # the same letter in two pieces
    ("ISTANBUL HOSTS THE SUMMIT", "ISTANBUL"),
    ("The Ottoman archives are open.", "Ottoman"),
])
def test_a_mention_stops_the_issue(strict, full, text, word):
    full["news_facts"][1]["text"] = text
    strict.add(full)
    found = check(strict)
    assert f'The text mentions "{word}", which is off limits for this site. Look at: News fact 2 , "text".'.replace(" ,", ",") in found
    assert "Choose another story." in found


@pytest.mark.parametrize("text", ["Turkmenistan sells gas.", "Turkic states met.", "East Turkistan is an old name.", "Nothing to see here."])
def test_other_names_are_fine(strict, full, text):
    full["news_facts"][1]["text"] = text
    strict.add(full)
    assert check(strict) == ""


def test_every_part_that_readers_see_is_checked(strict, full):
    full["headline"] = "Velmora and Turkey Open a Canal"
    full["sources"][0]["title"] = "Ankara Comments on the Canal"
    full["responses"][1]["paragraphs"][0]["text"] = "Turkish trade could speed it up."
    full["data_table"]["rows"][0][0] = "Istanbul"
    full["sources"][1]["url"] = "https://news.example/turkey"  # nobody reads the inside of a link
    strict.add(full)
    report = strict.check(history=True)
    assert len(report.errors) == 1 and "; and 1 more." in errors(report)
    assert all(f'"{word}"' in errors(report) for word in ("Turkey", "Ankara", "Turkish", "Istanbul"))


def test_the_turkish_file_is_checked_too(strict, full):
    strict.add(full)
    strict.add_turkish({**turkish_words(full), "editor_note": "Yazarlar Türkiye'nin takvimi konusunda ayrılıyor."})
    report = strict.check(history=True)
    assert [finding.file for finding in report.errors] == ["content/2027-01-05.tr.json"] and '"Türkiye"' in errors(report)


def test_an_older_article_never_stops_a_new_one(strict, full):
    full["editor_note"] = "The authors disagree about Turkey."
    strict.add(full)
    strict.publish()
    strict.add(full_issue("2027-01-07"))
    assert check(strict) == ""
    assert strict.build().page("issues/2027-01-05/")  # and the site can still be built
    full["key_judgment"] = "The canal will open very late."
    strict.add(full)
    assert "off limits" in check(strict)  # but a changed one is checked again


def test_without_a_list_every_word_is_fine(project, full):
    full["editor_note"] = "The authors disagree about Turkey."
    project.add(full)
    assert check(project) == ""
