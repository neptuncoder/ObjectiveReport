"""Shared tools for the tests.

Each test works in its own temporary copy of the project, so the tests never
touch the real issues. Every country in the test issues is invented.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402
import languages  # noqa: E402
import validate  # noqa: E402
from pages import Site  # noqa: E402

TODAY = date(2027, 1, 10)
BASE_URL = "https://someone.github.io/some-repo"


def _source(source_id: str, outlet: str, kind: str = "news") -> dict:
    return {
        "id": source_id, "outlet": outlet, "title": f"Report {source_id}", "date": "2027-01-04",
        "url": f"https://news.example/{source_id}", "access": "full", "type": kind,
    }


def _news(text: str, ids: list[str], label: str) -> dict:
    return {"text": text, "source_ids": ids, "verification": label}


def full_issue(day: str = "2027-01-05") -> dict:
    """A small full issue that passes every check."""
    return {
        "date": day,
        "type": "full",
        "headline": "Velmora Opens a Second Canal",
        "primary_topic": "Middle East",
        "secondary_topics": ["NATO"],
        "lead_model": "Model A",
        "confidence": "moderate",
        "key_judgment": "The canal will open late and cost more than planned.",
        "global_brief": [
            _news("Brief one.", ["s1", "s2"], "CONFIRMED"),
            _news("Brief two.", ["s3"], "CONFIRMED"),
            _news("Brief three.", ["s1"], "SINGLE-SOURCE"),
            _news("Brief four.", ["s1", "s2"], "DISPUTED"),
            _news("Brief five.", ["s4"], "SINGLE-SOURCE"),
        ],
        "news_facts": [
            _news("Velmora announced the canal.", ["s1", "s2"], "CONFIRMED"),
            _news("The law sets a budget.", ["s3"], "CONFIRMED"),
        ],
        "analysis": [
            {"kind": "fact", "text": "The law sets a budget.", "source_ids": ["s3"]},
            {"heading": "Why the Budget Matters", "kind": "assessment", "text": "The budget is too small.", "source_ids": ["s3"]},
            {"kind": "speculation", "text": "It may double.", "source_ids": []},
        ],
        "data_table": {
            "title": "Ships per day",
            "columns": ["Year", "Ships", "Share"],
            "rows": [["2025", 1200, "40%"], ["2026", 1450.5, None]],
            "source_ids": ["s4"],
            "calculation": "Ships divided by days.",
            "chart": {"label_column": "Year", "value_column": "Ships"},
        },
        "counterargument": {"text": "The canal may open on time.", "source_ids": ["s2"]},
        "scenarios": [
            {"title": "Late", "description": "It opens late.", "probability": 60, "indicators": ["Work stops."]},
            {"title": "On time", "description": "It opens on time.", "probability": 40, "indicators": ["Water flows."]},
        ],
        "actions": [{"actor": "Velmora", "action": "Publish the costs."}],
        "responses": [
            {"model": "Model C", "challenged_claim": "The budget is too small.",
             "paragraphs": [{"kind": "assessment", "text": "The law allows more money.", "source_ids": ["s3"]}]},
            {"model": "Model D", "challenged_claim": "The canal will open late.",
             "paragraphs": [{"kind": "speculation", "text": "Trade could speed it up.", "source_ids": []}]},
        ],
        "editor_note": "The authors disagree about the schedule.",
        "forecast": {
            "id": f"F-{day}", "statement": "The canal will open after June 30, 2027.",
            "probability": 60, "deadline": "2027-06-30",
        },
        "sources": [
            _source("s1", "Velmora Courier"), _source("s2", "Ostmere Ledger"),
            _source("s3", "Parliament of Velmora", "primary"), _source("s4", "Canal Office", "raw data"),
        ],
    }


def brief_issue(day: str = "2027-01-06") -> dict:
    issue = full_issue(day)
    return {
        "date": day, "type": "brief", "headline": "A Quiet Day in Velmora",
        "global_brief": issue["global_brief"], "sources": issue["sources"],
    }


# The Turkish words for every text of the issues above.
IN_TURKISH = {
    "Velmora Opens a Second Canal": "Velmora İkinci Bir Kanal Açıyor",
    "Velmora Plans a Canal": "Velmora Bir Kanal Planlıyor",
    "A Quiet Day in Velmora": "Velmora'da Sakin Bir Gün",
    "The canal will open late and cost more than planned.": "Kanal geç açılacak ve planlanandan pahalıya mal olacak.",
    "Brief one.": "Birinci haber.", "Brief two.": "İkinci haber.", "Brief three.": "Üçüncü haber.",
    "Brief four.": "Dördüncü haber.", "Brief five.": "Beşinci haber.",
    "Velmora announced the canal.": "Velmora kanalı duyurdu.",
    "The law sets a budget.": "Yasa bir bütçe belirliyor.",
    "Why the Budget Matters": "Bütçe Neden Önemli",
    "The budget is too small.": "Bütçe çok küçük.",
    "It may double.": "İki katına çıkabilir.",
    "Ships per day": "Günlük gemi sayısı", "Year": "Yıl", "Ships": "Gemi", "Share": "Pay",
    "2025": "2025", "2026": "2026", "40%": "%40",
    "Ships divided by days.": "Gemi sayısı gün sayısına bölündü.",
    "The canal may open on time.": "Kanal zamanında açılabilir.",
    "Late": "Geç", "It opens late.": "Kanal geç açılır.", "Work stops.": "Çalışmalar durur.",
    "On time": "Zamanında", "It opens on time.": "Kanal zamanında açılır.", "Water flows.": "Su akar.",
    "Velmora": "Velmora", "Publish the costs.": "Maliyeti yayımlasın.",
    "The law allows more money.": "Yasa daha fazla paraya izin veriyor.",
    "The canal will open late.": "Kanal geç açılacak.",
    "Trade could speed it up.": "Ticaret süreci hızlandırabilir.",
    "The authors disagree about the schedule.": "Yazarlar takvim konusunda ayrılıyor.",
    "The canal will open after June 30, 2027.": "Kanal 30 Haziran 2027'den sonra açılacak.",
    "A reader disputed a figure.": "Bir okur bir rakama itiraz etti.",
}


def withdrawn(issue: dict, **fields) -> dict:
    """The same issue after its article was taken down."""
    kept = {name: copy.deepcopy(issue[name]) for name in ("date", "lead_model", "forecast") if name in issue}
    return {**kept, "type": "withdrawn", "withdrawn_on": "2027-01-10", "reason": "A reader disputed a figure.", **fields}


def turkish_words(issue: dict) -> dict:
    """The Turkish file of one of the issues above. A text without a translation stops the test."""
    def translated(value):
        if isinstance(value, dict):
            return {name: item if name == "date" else translated(item) for name, item in value.items()}
        if isinstance(value, list):
            return [translated(item) for item in value]
        if not isinstance(value, str):
            return value
        number = re.fullmatch(r"Velmora Opens Canal Number ([0-9]+)", value)
        return f"Velmora {number[1]} Numaralı Kanalı Açıyor" if number else IN_TURKISH[value]
    return translated(languages.words_of(issue))


class Project:
    """A temporary copy of the project."""

    def __init__(self, root: Path):
        self.root = root
        (root / "content" / "samples").mkdir(parents=True)
        shutil.copytree(ROOT / "data", root / "data")
        self.write("data/forecast_outcomes.json", [])
        self.write("data/corrections.json", [])
        (root / "config.yaml").write_text(
            'site_name: "ObjectiveReport"\ntagline: "One analysis each day"\ntagline_tr: "Her gün yeni bir analiz"\n'
            f'base_url: "{BASE_URL}"\ncontact_email: "desk@example.com"\n',
            encoding="utf-8",
        )

    def write(self, file: str, data) -> None:
        text = data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False)
        (self.root / file).write_text(text, encoding="utf-8")

    def add(self, issue: dict, name: str | None = None) -> None:
        self.write(f"content/{name or issue['date']}.json", issue)

    def add_turkish(self, words: dict, name: str | None = None) -> None:
        self.write(f"content/{name or words['date']}.tr.json", words)

    def add_sample(self, issue: dict) -> None:
        self.write(f"content/samples/{issue['date']}.json", {"sample": True, **issue})

    def check(self, **options) -> validate.Report:
        options = {"links": "none", "history": False, "today": TODAY, **options}
        return validate.run(self.root, **options)[0]

    def build(self, folder: str = "_site", **options) -> Site:
        """Build the live site here, the same way build.py does."""
        for needed in ("templates", "static"):
            if not (self.root / needed).exists():
                shutil.copytree(ROOT / needed, self.root / needed)
        build.build_site(self.root, folder, **{"today": TODAY, **options})
        return Site(self.root / folder, BASE_URL)

    def preview(self, **options) -> Site:
        """Build the preview here, with the sample issues."""
        return self.build("_preview", include_samples=True, **options)

    def git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
             "-c", "commit.gpgsign=false", *args],
            cwd=self.root, capture_output=True, text=True, check=True,
        )
        return done.stdout.strip()

    def publish(self) -> str:
        """Save everything as the published version, on a branch called main."""
        if not (self.root / ".git").exists():
            self.git("init", "--quiet", "--initial-branch=main")
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "--message", "Publish")
        return self.git("rev-parse", "HEAD")


# --- Finished sites, built once and only looked at by the tests ---------------

HOSTILE = "\"'><script>alert(1)</script><img src=x onerror=alert(1)></p></title><!-- {{ 7*7 }} {% raw %} &lt;b&gt; &amp;"
FREE_TEXT = {"heading", "headline", "key_judgment", "text", "title", "columns", "rows", "calculation", "label_column",
             "value_column", "description", "indicators", "actor", "action", "challenged_claim", "editor_note",
             "statement", "outlet", "explanation", "what_was_wrong", "what_changed", "explanation_tr", "what_was_wrong_tr",
             "what_changed_tr", "global_brief", "news_facts", "counterargument", "paragraphs", "forecast"}


def with_text_added(value, extra: str, field: str = ""):
    """Add words to every free text in an issue. Dates, IDs, labels, and links stay the same."""
    if isinstance(value, dict):
        return {key: with_text_added(item, extra, key) for key, item in value.items()}
    if isinstance(value, list):
        return [with_text_added(item, extra, field) for item in value]
    return value + extra if isinstance(value, str) and field in FREE_TEXT else value


NOT_TRANSLATED = "2027-01-03"  # this one of the issues below has no Turkish file


def every_kind_of_issue(project: Project, extra: str = "") -> None:
    """Ten issues: all authors, all forecast results, a correction, and a brief as the newest one."""
    def add(issue: dict) -> None:
        project.add(with_text_added(issue, extra))
        if issue["date"] != NOT_TRANSLATED:
            project.add_turkish(with_text_added(turkish_words(issue), extra))

    letters = "ABCDE"
    topics = ["Middle East", "Western Europe and EU Policy", "Eastern Europe", "NATO", "Russia", "China", "Japan", "NATO"]
    for number, topic in enumerate(topics, start=1):
        issue = full_issue(f"2027-01-0{number}")
        lead = number % 5
        issue.update(headline=f"Velmora Opens Canal Number {number}", primary_topic=topic,
                     secondary_topics=["Russia"] if topic != "Russia" else [],
                     lead_model=f"Model {letters[lead]}", confidence=["high", "moderate", "low"][number % 3])
        for response, step in zip(issue["responses"], (1, 2)):
            response["model"] = f"Model {letters[(lead + step) % 5]}"
        issue["forecast"]["deadline"] = f"2027-{12 - number:02}-15"
        add(issue)
    add(brief_issue("2027-01-09"))

    late = full_issue("2026-12-30")
    late["headline"] = "Velmora Plans a Canal"
    late["forecast"].update(deadline="2027-01-05")
    add(late)

    results = [
        {"forecast_id": f"F-2027-01-0{number}", "outcome": outcome, "date_resolved": "2027-01-09",
         "explanation": f"This is why it is {outcome}.", "source_url": f"https://news.example/result-{number}?a=1&b=2"}
        for number, outcome in [(1, "correct"), (2, "incorrect"), (3, "unresolved")]
    ]
    del results[2]["source_url"]
    results[0]["explanation_tr"] = "Tahmin bu yüzden doğru."  # the others have no Turkish text
    project.write("data/forecast_outcomes.json", with_text_added(results, extra))
    project.write("data/corrections.json", with_text_added([
        {"date": "2027-01-08", "issue": "2027-01-04", "what_was_wrong": "The budget figure was wrong.",
         "what_changed": "We replaced it with the right one.",
         "what_was_wrong_tr": "Bütçe rakamı yanlıştı.", "what_changed_tr": "Doğrusunu yazdık."},
    ], extra))


@pytest.fixture(scope="session")
def sites(tmp_path_factory) -> dict[str, Site]:
    def fresh(name: str) -> Project:
        return Project(tmp_path_factory.mktemp(name) / "site")

    samples, live, hostile, harmless = fresh("samples"), fresh("live"), fresh("hostile"), fresh("harmless")
    shutil.copytree(ROOT / "content/samples", samples.root / "content/samples", dirs_exist_ok=True)
    every_kind_of_issue(live)
    every_kind_of_issue(hostile, " " + HOSTILE)
    every_kind_of_issue(harmless, " " + "x" * len(HOSTILE))
    return {"samples": samples.preview(), "live": live.build(), "hostile": hostile.build(),
            "harmless": harmless.build(), "empty": fresh("empty").build()}


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project(tmp_path / "site")


@pytest.fixture
def full() -> dict:
    return full_issue()


@pytest.fixture
def brief() -> dict:
    return brief_issue()


def errors(report: validate.Report) -> str:
    return "\n".join(str(finding) for finding in report.errors)


def warnings(report: validate.Report) -> str:
    return "\n".join(str(finding) for finding in report.warnings)


def changed(issue: dict, **fields) -> dict:
    return {**copy.deepcopy(issue), **fields}
