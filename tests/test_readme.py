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


def examples(language: str) -> list[str]:
    found = re.findall(rf"^ *```{language}\n(.*?)^ *```$", README, re.MULTILINE | re.DOTALL)
    return [textwrap.dedent(text) for text in found]


def address_of(heading: str) -> str:
    """The way GitHub turns a heading into the end of an address."""
    return "#" + re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


@pytest.mark.parametrize("text", [README, GUIDE], ids=["README", "SCHEMA"])
def test_every_link_leads_somewhere(text):
    headings = {address_of(heading) for heading in re.findall(r"^#+ (.+)$", text, re.MULTILINE)}
    links = re.findall(r"\]\(([^)]+)\)", text)
    assert links
    missing = [link for link in links if not link.startswith("https://")
               and not (link in headings if link.startswith("#") else (ROOT / link).is_file())]
    assert missing == []


@pytest.mark.parametrize("text", [README, GUIDE], ids=["README", "SCHEMA"])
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
