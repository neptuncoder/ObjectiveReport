"""Build the live website into the _site folder.

    python scripts/build.py

Every page is made twice: in English at the main address, and in Turkish under tr/.
The build stops if any issue has a problem, so a broken page is never made.
Sample issues are never part of this build. Only preview.py can show them.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import re
import shutil
import sys
import tempfile
import time
import traceback
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError, TemplateSyntaxError
from markupsafe import Markup, escape

import validate
from common import (
    ROOT, Config, FileProblem, cited_blocks, count_words, load_config, parse_date, today_utc,
)
from languages import ENGLISH, TURKISH, EnglishText, Language, in_turkish, load_words

LIVE_FOLDER = "_site"
PREVIEW_FOLDER = "_preview"
NOT_FOUND = "404.html"  # GitHub Pages shows this file when an address does not exist
HOME_PREVIOUS = 6
HOME_FORECASTS = 6
FEED_ISSUES = 30     # the RSS feed holds this many of the newest issues
ENOUGH_RESULTS = 10  # accuracy is shown only after this many resolved forecasts
SHORT_CELL = 18  # table entries up to this length are never split over two lines

# How firm a statement is. The style sheet draws these as solid, dashed, and dotted lines.
FIRMNESS = {
    "CONFIRMED": "solid", "SINGLE-SOURCE": "dashed", "DISPUTED": "dotted",
    "fact": "solid", "assessment": "dashed", "speculation": "dotted",
    "high": "solid", "moderate": "dashed", "low": "dotted",
}
# The English texts of these labels. data/tr.json has the Turkish ones.
SOURCE_TYPES = {"news": "News report", "primary": "Primary document", "raw data": "Raw data"}
ACCESS = {"full": "Full access", "partial": "Partial access"}
CONFIDENCE = {"high": "High confidence", "moderate": "Moderate confidence", "low": "Low confidence"}
STATUS_LABELS = {"open": "Open", "correct": "Correct", "incorrect": "Incorrect", "unresolved": "Unresolved"}
NO_VALUE = "n/a"
NO_STATEMENT = "The statement of this forecast was taken down with its article."


class BuildProblem(Exception):
    """The site cannot be built. The message is ready to print."""


# --------------------------------------------------------------------------
# Small text helpers
# --------------------------------------------------------------------------

def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


_MONTH_AND_DAY = re.compile(rf"\b({'|'.join(ENGLISH.months)}) (?=[0-9]{{1,2}}\b)")
_DAY_AND_MONTH = re.compile(rf"\b([0-9]{{1,2}}) (?=(?:{'|'.join(TURKISH.months)})\b)")


def print_style(text: str) -> str:
    """Small touches of good printing, for plain text only.

    Quotation marks become curly. "Model A", "June 30", and "30 Haziran" are never split over two lines.
    """
    text = re.sub(r"\bModel (?=[A-E]\b)", "Model\u00a0", text)
    text = _MONTH_AND_DAY.sub("\\1\u00a0", text)
    text = _DAY_AND_MONTH.sub("\\1\u00a0", text)
    text = re.sub(r"'(?=\d\ds?\b)", "\u2019", text)                             # '90s
    text = re.sub(r"(?<![^\s(\[{\u2014\u2013/\"\u201c-])'(?=\S)", "\u2018", text)  # opening single
    text = text.replace("'", "\u2019")
    text = re.sub(r"(?<![^\s(\[{\u2014\u2013/\u2018-])\"(?=\S)", "\u201c", text)   # opening double
    return text.replace('"', "\u201d")


def shown_text(text: str) -> str:
    """A text on a page. English words on a Turkish page are marked, so that screen readers pronounce them right."""
    text, is_english = print_style(text), isinstance(text, EnglishText)
    return Markup('<span lang="en">{}</span>').format(text) if is_english else text


def safe_link(url: str) -> str:
    """A second lock on the door: only ordinary web addresses can become links."""
    return url if url.startswith(("https://", "http://")) else "#"


def shorten(text: str, limit: int = 200) -> str:
    kind, text = type(text), " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",;:.") + "\u2026"
    return kind(text)


def feed_date(day: date) -> str:
    """The date format of RSS. Noon GMT is the same calendar day for nearly every reader."""
    return format_datetime(datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc), usegmt=True)


def feed_text(text: str) -> str:
    """News readers show a description as HTML, so its codes are escaped here once more than on a page."""
    return str(escape(text))


def feed_title(text: str) -> str:
    """Some news readers show titles as plain text and some as HTML. This is safe and readable in both."""
    return text.replace("<", "&lt;").replace(">", "&gt;")


def table_cell(value: Any, first_column: bool, language: Language = ENGLISH) -> str:
    if value is None:
        return language.say(NO_VALUE)
    if isinstance(value, str):
        return value
    if first_column:
        return str(value)
    if isinstance(value, float) and value.is_integer() and abs(value) >= 1e15:
        value = int(value)
    return language.number(value)


# Such as +4.3%, $1,200, or in Turkish %4,3
_NUMBER_LIKE = re.compile(r"[+\-\u2212]?%?[$\u20ac\u00a3\u00a5\u20ba]?[0-9][0-9,.]*%?")


# --------------------------------------------------------------------------
# Preparing the content for the templates
# --------------------------------------------------------------------------

def _own_words(entry: dict, language: Language) -> dict:
    """A model or a topic in one language. The Turkish words replace the English ones."""
    return {**entry, **entry["tr"]} if language.code == "tr" else entry


def prepare_models(models: list[dict], language: Language = ENGLISH) -> dict[str, dict]:
    return {
        model["name"]: {**_own_words(model, language), "slug": slug(model["name"]), "path": f"models/{slug(model['name'])}/"}
        for model in sorted(models, key=lambda model: model["name"])
    }


def prepare_topics(topics: list[dict], language: Language = ENGLISH) -> dict[str, dict]:
    """The topics by their English names. An address is the same in both languages, apart from its beginning."""
    return {
        topic["name"]: {**_own_words(topic, language), "slug": slug(topic["name"]), "path": f"topics/{slug(topic['name'])}/"}
        for topic in topics
    }


def in_language(entry: dict, name: str, language: Language) -> str:
    """A text of the corrections log or of a forecast result. Its Turkish version is optional."""
    if language.code != "tr":
        return entry[name]
    return entry.get(f"{name}_tr") or EnglishText(entry[name])


def reading_minutes(issue: dict, language: Language = ENGLISH) -> int:
    """Count the words a reader meets from top to bottom, without the source list."""
    words = count_words(issue["headline"], issue.get("key_judgment"), issue.get("editor_note"))
    words += count_words(*(block.get("text") for _, block in cited_blocks(issue)))
    for scenario in issue.get("scenarios", []):
        words += count_words(scenario["title"], scenario["description"], *scenario["indicators"])
    for action in issue.get("actions", []):
        words += count_words(action["actor"], action["action"])
    for response in issue.get("responses", []):
        words += count_words(response["challenged_claim"])
    if "forecast" in issue:
        words += count_words(issue["forecast"]["statement"])
    return max(1, math.ceil(words / language.words_per_minute))


def prepare_table(table: dict, cite, language: Language = ENGLISH) -> dict:
    columns, rows = table["columns"], table["rows"]
    chart_column = columns.index(table["chart"]["value_column"]) if "chart" in table else None
    largest = max(row[chart_column] for row in rows) if chart_column is not None else 0

    def is_number_column(position: int) -> bool:
        values = [row[position] for row in rows if row[position] is not None]
        return bool(values) and position > 0 and all(
            isinstance(value, (int, float)) or _NUMBER_LIKE.fullmatch(value) for value in values)

    number_columns = [is_number_column(position) for position in range(len(columns))]
    prepared_rows = []
    for row in rows:
        cells = []
        for position, value in enumerate(row):
            text = table_cell(value, position == 0, language)
            if number_columns[position] and text.startswith("-"):
                text = "\u2212" + text[1:]  # a real minus sign
            cells.append({
                "text": text,
                "number": number_columns[position],
                "short": len(text) <= SHORT_CELL,
                "bar": round(100 * value / largest, 2) if position == chart_column else None,
            })
        prepared_rows.append(cells)
    return {
        "title": table["title"],
        "columns": [{"name": name, "number": number_columns[i], "bar": i == chart_column}
                    for i, name in enumerate(columns)],
        "rows": prepared_rows,
        "calculation": table.get("calculation"),
        "cites": cite(table),
    }


def prepare_issue(raw: dict, *, sample: bool, models: dict, topics: dict,
                  corrections: list[dict], language: Language = ENGLISH) -> dict:
    """Turn one checked issue into everything its page needs. Its texts are already in the right language."""
    made, long_date = parse_date(raw["date"]), language.long_date
    numbers = {source["id"]: number for number, source in enumerate(raw["sources"], start=1)}
    sources = [{
        **source,
        "number": numbers[source["id"]],
        "date_long": long_date(source["date"]),
        "type_label": language.say(SOURCE_TYPES[source["type"]]),
        "access_label": language.say(ACCESS[source["access"]]),
        "url": safe_link(source["url"]),
    } for source in raw["sources"]]
    by_id = {source["id"]: source for source in sources}

    # The first place that cites each source gets an anchor, so readers can go back to it.
    first_use: dict[str, int] = {}
    for _, block in cited_blocks(raw):
        for source_id in block["source_ids"]:
            first_use.setdefault(source_id, id(block))

    def cite(block: dict) -> list[dict]:
        return [{
            "number": numbers[source_id],
            "outlet": by_id[source_id]["outlet"],
            "anchor": f"cite-{numbers[source_id]}" if first_use[source_id] == id(block) else None,
        } for source_id in sorted(block["source_ids"], key=numbers.get)]

    def news(items: list[dict]) -> list[dict]:
        return [{
            "text": item["text"], "label": language.say(item["verification"]),
            "firmness": FIRMNESS[item["verification"]], "cites": cite(item),
            "sources": [by_id[source_id] for source_id in item["source_ids"]],
        } for item in items]

    def paragraphs(items: list[dict]) -> list[dict]:
        return [{
            "heading": item.get("heading"),  # only the lead analysis has subheadings
            "text": item["text"], "label": language.say(item["kind"].capitalize()),
            "firmness": FIRMNESS[item["kind"]], "cites": cite(item),
        } for item in items]

    name = f"sample-{raw['date']}" if sample else raw["date"]
    issue = {
        "is_sample": sample,
        "is_withdrawn": False,
        "is_full": raw["type"] == "full",
        "slug": name,
        "path": f"issues/{name}/",
        "date": made,
        "iso": raw["date"],
        "date_long": long_date(made),
        "month": raw["date"][:7],
        "month_long": long_date(raw["date"][:7]),
        "headline": raw["headline"],
        "is_translated": not isinstance(raw["headline"], EnglishText),
        "minutes": reading_minutes(raw, ENGLISH if isinstance(raw["headline"], EnglishText) else language),
        "topics": [topics[topic] for topic in
                   ([raw["primary_topic"]] if "primary_topic" in raw else []) + raw.get("secondary_topics", [])],
        "lead": models.get(raw.get("lead_model")),
        "global_brief": news(raw["global_brief"]),
        "sources": sources,
        "corrections": [{**entry, "date_long": long_date(entry["date"]),
                         "what_was_wrong": in_language(entry, "what_was_wrong", language),
                         "what_changed": in_language(entry, "what_changed", language)}
                        for entry in sorted(corrections, key=lambda entry: entry["date"])
                        if entry["issue"] == raw["date"]],
        "previous": None,
        "next": None,
        "forecast": None,
    }
    if not issue["is_full"]:
        issue["summary"] = shorten(raw["global_brief"][0]["text"])
        return issue

    issue.update({
        "summary": raw["key_judgment"],
        "key_judgment": raw["key_judgment"],
        "confidence": language.say(CONFIDENCE[raw["confidence"]]),
        "confidence_firmness": FIRMNESS[raw["confidence"]],
        "news_facts": news(raw["news_facts"]),
        "analysis": paragraphs(raw["analysis"]),
        "table": prepare_table(raw["data_table"], cite, language) if "data_table" in raw else None,
        "counterargument": {"text": raw["counterargument"]["text"], "cites": cite(raw["counterargument"])},
        "scenarios": raw["scenarios"],
        "actions": raw["actions"],
        "responses": [{
            "model": models[response["model"]],
            "claim": response["challenged_claim"],
            "paragraphs": paragraphs(response["paragraphs"]),
        } for response in raw["responses"]],
        "editor_note": raw["editor_note"],
    })
    return issue


def prepare_withdrawn(raw: dict, *, sample: bool, models: dict[str, dict], language: Language = ENGLISH) -> dict:
    """An article that was taken down. Its page shows only the reason and the forecast."""
    name = f"sample-{raw['date']}" if sample else raw["date"]
    return {
        "is_sample": sample,
        "is_withdrawn": True,
        "path": f"issues/{name}/",
        "date": parse_date(raw["date"]),
        "iso": raw["date"],
        "date_long": language.long_date(raw["date"]),
        "withdrawn_iso": raw["withdrawn_on"],
        "withdrawn_long": language.long_date(raw["withdrawn_on"]),
        "reason": raw["reason"],
        "is_translated": not isinstance(raw["reason"], EnglishText),
        "lead": models.get(raw.get("lead_model")),
        "forecast": None,
    }


def prepare_forecast(raw: dict, issue: dict, outcomes: dict[str, dict], today: date, language: Language = ENGLISH) -> dict:
    forecast = raw["forecast"]
    deadline = parse_date(forecast["deadline"])
    outcome = outcomes.get(forecast["id"])
    status = outcome["outcome"] if outcome else "open"
    result = None
    if outcome:
        result = {
            "explanation": in_language(outcome, "explanation", language),
            "date_long": language.long_date(outcome["date_resolved"]),
            "url": safe_link(outcome["source_url"]) if "source_url" in outcome else None,
        }
    return {
        "id": forecast["id"],
        "statement": forecast["statement"] if "statement" in forecast else language.say(NO_STATEMENT),
        "probability": int(forecast["probability"]),
        "deadline": deadline,
        "deadline_iso": forecast["deadline"],
        "deadline_long": language.long_date(deadline),
        "status": status,
        "status_label": language.say(STATUS_LABELS[status]),
        "is_late": status == "open" and deadline < today,
        "result": result,
        "model": issue["lead"],
        "issue": issue,
    }


def count_results(forecasts: list[dict]) -> dict:
    """Count the forecasts by status. Accuracy stays None until there are enough results to judge."""
    counts = {status: sum(forecast["status"] == status for forecast in forecasts) for status in STATUS_LABELS}
    correct, incorrect = counts["correct"], counts["incorrect"]
    resolved, accuracy = correct + incorrect, None
    if resolved >= ENOUGH_RESULTS:
        accuracy = math.floor(100 * correct / resolved + 0.5)
        # Rounding must never hide a result: 100% means no mistake at all, and 0% means no success at all.
        if incorrect:
            accuracy = min(accuracy, 99)
        if correct:
            accuracy = max(accuracy, 1)
    return {"all": len(forecasts), **counts, "resolved": resolved, "accuracy": accuracy}


def prepare_site(content: validate.Content, *, include_samples: bool, today: date, language: Language = ENGLISH) -> dict:
    models, topics = prepare_models(content.models, language), prepare_topics(content.topics, language)
    groups = [(content.issues, content.turkish, content.outcomes, content.corrections, False)]
    if include_samples:
        groups.append((content.samples, content.sample_turkish, content.sample_outcomes, content.sample_corrections, True))

    issues, withdrawn = [], []
    for raw_issues, turkish, outcomes, corrections, sample in groups:
        by_id = {outcome["forecast_id"]: outcome for outcome in outcomes}
        for name, raw in raw_issues.items():
            if language.code == "tr":
                raw = in_turkish(raw, turkish.get(name))
            if raw["type"] == "withdrawn":
                issue = prepare_withdrawn(raw, sample=sample, models=models, language=language)
            else:
                issue = prepare_issue(raw, sample=sample, models=models, topics=topics, corrections=corrections, language=language)
            issue["has_turkish"] = name in turkish
            if "forecast" in raw:
                issue["forecast"] = prepare_forecast(raw, issue, by_id, today, language)
            (withdrawn if issue["is_withdrawn"] else issues).append(issue)

    # Newest first. On the same day, a real issue comes before a sample.
    def newest_first(entries: list[dict]) -> list[dict]:
        return sorted(entries, key=lambda issue: (issue["date"], not issue["is_sample"]), reverse=True)

    issues, withdrawn = newest_first(issues), newest_first(withdrawn)
    for newer, older in zip(issues, issues[1:]):
        newer["previous"], older["next"] = older, newer

    # A withdrawn article leaves every list, but its forecast stays in the record.
    forecasts = [issue["forecast"] for issue in newest_first(issues + withdrawn) if issue["forecast"]]
    open_forecasts = sorted((f for f in forecasts if f["status"] == "open" and not f["issue"]["is_withdrawn"]), key=lambda f: f["deadline"])
    corrections = [{**entry, "article": issue} for issue in issues for entry in issue["corrections"]]
    corrections += [{"date": issue["withdrawn_iso"], "date_long": issue["withdrawn_long"], "article": issue} for issue in withdrawn]
    corrections.sort(key=lambda entry: entry["date"], reverse=True)

    for topic in topics.values():
        topic["issues"] = [issue for issue in issues if any(item is topic for item in issue["topics"])]
    for model in models.values():
        model["articles"] = [issue for issue in issues if issue["lead"] is model]
        model["responses"] = [
            {"issue": issue, "number": number, "claim": response["claim"]}
            for issue in issues for number, response in enumerate(issue.get("responses", []), start=1)
            if response["model"] is model
        ]
        model["forecasts"] = [forecast for forecast in forecasts if forecast["model"] is model]
        model["record"] = count_results(model["forecasts"])

    return {
        "issues": issues, "withdrawn": withdrawn, "models": models, "topics": topics, "corrections": corrections,
        "forecasts": forecasts, "open_forecasts": open_forecasts, "record": count_results(forecasts),
    }


# --------------------------------------------------------------------------
# Writing the pages
# --------------------------------------------------------------------------

def template_reader(folder: Path, language: Language = ENGLISH) -> Environment:
    """Reads the templates. Their own texts come out in the given language."""
    env = Environment(
        loader=FileSystemLoader(folder),
        autoescape=True,             # every value is escaped, in every template
        undefined=StrictUndefined,   # a misspelled name stops the build
        trim_blocks=True, lstrip_blocks=True,
        extensions=["jinja2.ext.i18n"],
    )
    env.policies["ext.i18n.trimmed"] = True  # a text may run over several lines of a template
    env.install_gettext_callables(language.gettext, language.ngettext, newstyle=True)
    return env


class Writer:
    """Fills in the templates and writes the finished pages of one language."""

    def __init__(self, root: Path, out: Path, config: Config, language: Language, shared: dict):
        if language.code == "tr" and config.tagline_tr:
            config = dataclasses.replace(config, tagline=config.tagline_tr)
        self.root, self.out, self.config, self.language = root, out, config, language
        self.versions: dict[str, str] = {}
        self.pages: list[str] = []
        env = template_reader(root / "templates", language)
        # "typo" is for texts on a page, and "plain" is for titles, descriptions, and the feed, where no tag may be.
        env.filters.update(typo=shown_text, plain=print_style, shorten=shorten, long_date=language.long_date,
                           percent=language.percent, feed_date=feed_date, feed_text=feed_text, feed_title=feed_title)
        env.globals.update(shared, site=config, url=self.url, asset=self.asset, absolute=self.absolute, shared_file=self.shared_file,
                           language=language, main_language=ENGLISH, other_language=ENGLISH if language.code == "tr" else TURKISH)
        self.env = env

    def url(self, path: str = "", language: Language | None = None) -> str:
        """The address of a page inside this site, including the repository name."""
        return f"{self.config.base_path}/{(language or self.language).folder}{path}"

    def absolute(self, path: str = "", language: Language | None = None) -> str:
        return f"{self.config.base_url}/{(language or self.language).folder}{path}"

    def shared_file(self, path: str) -> str:
        """The address of a font or a picture. Both languages use the same ones."""
        return f"{self.config.base_path}/static/{path}"

    def asset(self, path: str) -> str:
        """A style sheet or script. The code at the end changes when the file changes."""
        if path not in self.versions:
            file = self.root / "static" / path
            if not file.is_file():
                raise BuildProblem(f"A template asks for static/{path}, but there is no such file.")
            self.versions[path] = hashlib.sha256(file.read_bytes()).hexdigest()[:10]
        return f"{self.shared_file(path)}?v={self.versions[path]}"

    def page(self, template: str, path: str, **values: Any) -> None:
        """Write one page. The path "archive/" becomes archive/index.html, or tr/archive/index.html in Turkish."""
        self.file(template, path + "index.html" if path == "" or path.endswith("/") else path, path=path, **values)
        self.pages.append(path)

    def file(self, template: str, name: str, **values: Any) -> None:
        """Fill in one template and save the result under this name, in the folder of the language."""
        try:
            text = self.env.get_template(template).render(**values)
        except TemplateError as problem:
            raise BuildProblem(self._explain(template, problem)) from problem
        target = self.out / self.language.folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")

    def _explain(self, template: str, problem: TemplateError) -> str:
        """Say which template has the mistake, and on which line."""
        if isinstance(problem, TemplateSyntaxError):
            name, line = problem.name or template, problem.lineno
        else:
            steps = [step for step in traceback.extract_tb(problem.__traceback__)
                     if Path(step.filename).suffix in (".html", ".xml")]
            name, line = (Path(steps[-1].filename).name, steps[-1].lineno) if steps else (template, "?")
        return f"There is a mistake in templates/{name}, line {line}: {problem}"


def write_pages(writer: Writer, data: dict) -> None:
    issues = data["issues"]

    writer.page(
        "home.html", "", section="home",
        latest=issues[0] if issues else None,
        previous=issues[1:1 + HOME_PREVIOUS],
        forecasts=data["open_forecasts"][:HOME_FORECASTS],
        open_count=data["record"]["open"],
    )
    for issue in issues:
        writer.page("issue.html", issue["path"], section="", issue=issue)
    for issue in data["withdrawn"]:
        writer.page("withdrawn.html", issue["path"], section="", issue=issue)

    months: list[dict] = []
    for issue in issues:
        if not months or months[-1]["key"] != issue["month"]:
            months.append({"key": issue["month"], "name": issue["month_long"], "issues": []})
        months[-1]["issues"].append(issue)
    writer.page("archive.html", "archive/", section="archive", months=months, issues=issues)

    writer.page("topics.html", "topics/", section="topics")
    for topic in data["topics"].values():
        writer.page("topic.html", topic["path"], section="topics", topic=topic)

    writer.page("models.html", "models/", section="models")
    for model in data["models"].values():
        writer.page("model.html", model["path"], section="models", model=model)

    writer.page("forecasts.html", "forecasts/", section="forecasts", forecasts=data["forecasts"],
                record=data["record"], statuses={status: writer.language.say(name) for status, name in STATUS_LABELS.items()})
    writer.page("methodology.html", "methodology/", section="methodology")
    writer.page("corrections.html", "corrections/", section="corrections", corrections=data["corrections"])
    writer.page("about.html", "about/", section="about")
    writer.page("disclaimer.html", "disclaimer/", section="disclaimer")
    if writer.language is ENGLISH:
        writer.page("404.html", NOT_FOUND, section="")  # one page for both languages, because GitHub Pages has only one

    # A feed is in one language only, so articles that are not translated yet stay out of the Turkish one.
    writer.file("feed.xml", "feed.xml", issues=[issue for issue in issues if issue["is_translated"]][:FEED_ISSUES])


def pages_for_search_engines(writer: Writer, data: dict) -> list[dict]:
    """The pages of one language, with the last change of each issue.

    The "not found" page, the samples, withdrawn articles, and articles that are not translated yet are left out.
    """
    by_path = {issue["path"]: issue for issue in data["issues"] + data["withdrawn"]}
    pages = []
    for path in writer.pages:
        issue = by_path.get(path)
        if path == NOT_FOUND or (issue and (issue["is_sample"] or issue["is_withdrawn"] or not issue["is_translated"])):
            continue
        dates = [issue["iso"], *(entry["date"] for entry in issue["corrections"])] if issue else []
        pages.append({"address": writer.absolute(path), "changed": max(dates, default=None)})
    return pages


def _patiently(action, *args) -> None:
    """Windows sometimes holds a file for a moment, so try a few times."""
    for attempt in range(6):
        try:
            action(*args)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.2)


def _swap_in(work: Path, out: Path) -> None:
    """Replace the old site with the new one. If that fails, put the old one back."""
    old = work.with_name(work.name + "_old")
    had_old = out.exists()
    if had_old:
        _patiently(out.rename, old)
    try:
        _patiently(work.rename, out)
    except BaseException:
        if had_old:
            old.rename(out)
        raise
    if had_old:
        shutil.rmtree(old, ignore_errors=True)


def build_site(root: Path = ROOT, folder: str = LIVE_FOLDER, *, include_samples: bool = False,
               config: Config | None = None, today: date | None = None) -> list[str]:
    """Build every page in both languages. Return the list of page addresses.

    The site is built in a temporary folder and swapped in at the very end, so
    a failed build leaves the previous version untouched.
    """
    if folder not in (LIVE_FOLDER, PREVIEW_FOLDER):
        raise ValueError("The site can only be built into _site or _preview.")
    if include_samples and folder == LIVE_FOLDER:
        raise ValueError("Sample issues can never be part of the live site.")
    today = today or today_utc()

    report, content = validate.run(root, links="none", history=False, today=today)
    if report.errors:
        raise BuildProblem(validate.as_text(report))
    config = config or load_config(root)
    turkish = dataclasses.replace(TURKISH, words=load_words(root))

    out = root / folder
    work = Path(tempfile.mkdtemp(prefix="_build_tmp", dir=root))
    work.chmod(0o755)  # GitHub Pages must be allowed to read the finished folder
    try:
        pages, listed = [], []
        for language in (turkish, ENGLISH):
            data = prepare_site(content, include_samples=include_samples, today=today, language=language)
            writer = Writer(root, work, config, language, {
                "models": data["models"], "topics": data["topics"],
                "is_preview": folder == PREVIEW_FOLDER, "shows_samples": include_samples,
                "enough_results": ENOUGH_RESULTS,
            })
            write_pages(writer, data)
            pages = [language.folder + path for path in writer.pages] + pages
            listed = pages_for_search_engines(writer, data) + listed
        writer.file("sitemap.xml", "sitemap.xml", pages=listed)
        shutil.copytree(root / "static", work / "static")
        _swap_in(work, out)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return pages


def main() -> int:
    validate.safe_console()
    try:
        pages = build_site()
    except (BuildProblem, FileProblem) as problem:
        print(problem)
        print("The site was not built.")
        return 1
    print(f"Built {len(pages)} pages in the {LIVE_FOLDER} folder. Sample issues are not included.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
