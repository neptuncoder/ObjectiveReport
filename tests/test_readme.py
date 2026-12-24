"""The README stays true: its links, commands, names, and examples are compared with the real project."""

from __future__ import annotations

import json
import re
import textwrap
from datetime import date

import pytest
import yaml

from conftest import ROOT, errors, full_issue

README = (ROOT / "README.md").read_text(encoding="utf-8")
GUIDE = (ROOT / "SCHEMA.md").read_text(encoding="utf-8")
DUET = (ROOT / "DUET.md").read_text(encoding="utf-8")


def examples(language: str) -> list[str]:
    found = re.findall(rf"^ *```{language}\n(.*?)^ *```$", README, re.MULTILINE | re.DOTALL)
    return [textwrap.dedent(text) for text in found]


def address_of(heading: str) -> str:
    """The way GitHub turns a heading into the end of an address."""
    return "#" + re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


@pytest.mark.parametrize("text", [README, GUIDE, DUET], ids=["README", "SCHEMA", "DUET"])
def test_every_link_leads_somewhere(text):
    headings = {address_of(heading) for heading in re.findall(r"^#+ (.+)$", text, re.MULTILINE)}
    links = re.findall(r"\]\(([^)]+)\)", text)
    assert links
    missing = [link for link in links if not link.startswith("https://")
               and not (link in headings if link.startswith("#") else (ROOT / link).is_file())]
    assert missing == []


@pytest.mark.parametrize("text", [README, GUIDE, DUET], ids=["README", "SCHEMA", "DUET"])
def test_every_command_exists(text):
    found = re.findall(r"python (scripts/\w+\.py)([ \w-]*)", text)
    assert found
    for script, options in found:
        source = (ROOT / script).read_text(encoding="utf-8")
        assert all(f'"{option}"' in source for option in re.findall(r"--[\w-]+", options)), (script, options)


def test_the_places_in_the_table_exist():
    table = README.split("## What is in this repository")[1].split("\n## ")[0]
    places = [place for row in re.findall(r"^\| (`.+?) \|", table, re.MULTILINE) for place in re.findall(r"`([^`]+)`", row)]
    assert len(places) > 8 and [place for place in places if not (ROOT / place).exists()] == []


def test_github_shows_the_names_that_the_readme_uses():
    for file in ("validate.yml", "deploy.yml"):
        assert f"**{yaml.safe_load((ROOT / '.github/workflows' / file).read_text(encoding='utf-8'))['name']}**" in README
    check = yaml.safe_load((ROOT / ".github/workflows/validate.yml").read_text(encoding="utf-8"))["jobs"]["check"]["name"]
    assert f"type `{check}`" in README


def test_the_examples_can_be_used_as_they_are(project):
    outcomes, corrections = map(json.loads, examples("json"))
    project.add(full_issue("2027-01-05"))
    project.write("data/forecast_outcomes.json", outcomes)
    project.write("data/corrections.json", corrections)
    assert errors(project.check(today=date(2027, 7, 1))) == ""
    assert outcomes[0]["forecast_id"] == f"F-{corrections[0]['issue']}" == "F-2027-01-05"


def test_every_guide_has_the_same_week():
    """The weekday decides the lead author, so no text may name another day, author, or field."""
    fields = {model["name"]: model["specialty"] for model in json.loads((ROOT / "data/models.json").read_text(encoding="utf-8"))}
    rules, page = ((ROOT / file).read_text(encoding="utf-8") for file in ("EDITORIAL.md", "templates/methodology.html"))
    for day, model in zip(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"), sorted(fields), strict=True):
        assert all(f"| {day} | {model} | {fields[model]} |" in text for text in (README, DUET)), day
        assert f"{day}: {model}, {fields[model]}" in README  # the message for Claude Duet
        assert f"{model} on {day}" in rules and f"{model} on {day}" in page


def test_claude_duet_finds_every_page_and_name():
    start = "https://raw.githubusercontent.com/neptuncoder/ObjectiveReport/main/"
    pages = set(re.findall(re.escape(start) + r"([\w./-]+)", README + DUET))
    assert {"DUET.md", "EDITORIAL.md", "SCHEMA.md", "data/models.json", "content/samples/2026-12-21.json",
            "content/samples/2026-12-21.tr.json"} == pages
    assert [page for page in pages if not (ROOT / page).is_file()] == []
    check = yaml.safe_load((ROOT / ".github/workflows/validate.yml").read_text(encoding="utf-8"))["jobs"]["check"]["name"]
    assert f"**{check}**" in DUET and "Never merge" in DUET and "Never merge" in README


def test_an_issue_goes_online_only_after_the_publisher_approves_it():
    duet, readme = ((ROOT / name).read_text(encoding="utf-8") for name in ("DUET.md", "README.md"))
    assert "Never merge a pull request on your own." in duet
    assert "Do this only after the publisher tells you in your chat to publish the issue." in duet
    assert "Put nothing on GitHub or on the website before I tell you in this chat to publish the article." in readme
    workflows = "".join(file.read_text(encoding="utf-8") for file in (ROOT / ".github/workflows").glob("*.yml"))
    assert "contents: write" not in workflows and "/merge" not in workflows  # GitHub never merges by itself


def test_the_article_comes_to_the_chat_before_it_goes_to_github():
    """Everyone can read a pull request, so there is none before the publisher says so."""
    limits, *sections = DUET.split("\n## ")
    steps = {section[0]: section for section in sections if section[0].isdigit()}
    assert list(steps) == list("12345678")
    assert "Put nothing on GitHub before the publisher tells you in your chat to publish the article" in limits
    assert "PDF" in steps["7"] and "The run ends here." in steps["7"] and "github.com" not in steps["7"]
    assert "Create pull request" in steps["8"] and "Confirm merge" in steps["8"]
    assert [number for number, text in steps.items() if "/upload/" in text or "**Create" in text] == ["8"]


def test_the_publisher_gets_a_risk_list_with_every_issue():
    report = DUET.split("## 7. Send the article to the publisher")[1].split("\n## ")[0]
    assert "short risk list" in report and "Never call an issue safe or legally checked" in report
    assert "short list of sentences that somebody might complain about" in README


def test_no_text_claims_that_a_person_checks_the_issues():
    """Nobody promises that. The site and its guides may not say it, in either language."""
    places = [place for place in (ROOT / "templates").iterdir()] + [*ROOT.glob("*.md"), ROOT / "data/tr.json"]
    claims = (r"(A|One) (person|human) (reviews|approves|checks|reads)|(editor|publisher) (reviews|approves|checks|reads)"
              r"|human (review|approval|check)|(waits for|before|after) (your |an? )?approval"
              r"|(insan|kişi|editör|yayıncı)[^.\"]{0,40}(inceler|onaylar|denetler|kontrol eder|onayından geç)")
    assert re.search(claims, "A person approves each issue") and re.search(claims, "Her sayıyı bir insan yayımlanmadan önce onaylar")
    assert [place.name for place in places if re.search(claims, place.read_text(encoding="utf-8"), re.IGNORECASE)] == []
