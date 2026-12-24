"""Check every issue and data file, and explain any problem in plain English.

    python scripts/validate.py                 check everything; test links in new or changed issues
    python scripts/validate.py --skip-links    the same, without visiting any website
    python scripts/validate.py --all-links     test the links in every issue

PROBLEMS stop publication. WARNINGS do not; they point at places that need a second look.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker, ValidationError, validators

import linkcheck
from common import (
    DATE_NAME, ROOT, SCHEMA_FILE, TURKISH_END, Config, FileProblem, cited_blocks, count_words, dict_items,
    issue_files, load_config, parse_date, parse_json, read_json, source_ids, today_utc,
)
from languages import ENGLISH, TURKISH, numbers_in, text_pairs, with_words, words_of
from reading_copy import as_written, reading_copy

OUTCOMES_FILE = "data/forecast_outcomes.json"
CORRECTIONS_FILE = "data/corrections.json"
MODELS_FILE = "data/models.json"
TOPICS_FILE = "data/topics.json"
SAMPLE_OUTCOMES_FILE = "content/samples/forecast_outcomes.json"
SAMPLE_CORRECTIONS_FILE = "content/samples/corrections.json"

NO_COMMIT = re.compile(r"0{7,64}")


# --------------------------------------------------------------------------
# Collecting what we find
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Finding:
    file: str
    message: str
    fix: str = ""

    def __str__(self) -> str:
        return f"{self.message} {self.fix}".strip()


@dataclass
class Report:
    errors: list[Finding] = field(default_factory=list)
    warnings: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def error(self, file: str, message: str, fix: str = "") -> None:
        finding = Finding(file, message, fix)
        if finding not in self.errors:
            self.errors.append(finding)

    def warning(self, file: str, message: str, fix: str = "") -> None:
        finding = Finding(file, message, fix)
        if finding not in self.warnings:
            self.warnings.append(finding)

    def note(self, message: str) -> None:
        self.notes.append(message)


@dataclass
class Content:
    """Everything that was loaded, for later checks and for the site builder."""
    issues: dict[str, dict] = field(default_factory=dict)     # date -> issue
    samples: dict[str, dict] = field(default_factory=dict)
    turkish: dict[str, dict] = field(default_factory=dict)    # date -> the Turkish words of that issue
    sample_turkish: dict[str, dict] = field(default_factory=dict)
    models: list[dict] = field(default_factory=list)
    topics: list[dict] = field(default_factory=list)
    outcomes: list[dict] = field(default_factory=list)
    corrections: list[dict] = field(default_factory=list)
    sample_outcomes: list[dict] = field(default_factory=list)
    sample_corrections: list[dict] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)          # dates of issues that are not published yet, or differ
    changed_turkish: list[str] = field(default_factory=list)  # the same for the Turkish files


def show(value: Any, limit: int = 70) -> str:
    """Quote a piece of a file safely: one line, no hidden characters, not too long."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return f'"{text[:limit - 3]}..."' if len(text) > limit else f'"{text}"'


def join_words(words: Iterable[str], last: str = "and") -> str:
    items = list(words)
    if len(items) <= 1:
        return "".join(items)
    if len(items) == 2:
        return f"{items[0]} {last} {items[1]}"
    return f"{', '.join(items[:-1])}, {last} {items[-1]}"


# --------------------------------------------------------------------------
# Step 1: does the file match the format?
# --------------------------------------------------------------------------

_formats = FormatChecker(formats=())


@_formats.checks("date")
def _is_date(value: Any) -> bool:
    return not isinstance(value, str) or parse_date(value) is not None


@_formats.checks("partial-date")
def _is_partial_date(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    return parse_date(value + "-01-01"[len(value) - 4:]) is not None


@_formats.checks("web-address")
def _is_web_address(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    try:
        parts = urlsplit(value)
        host = parts.hostname or ""
        parts.port  # raises ValueError when the port is not a number
    except ValueError:
        return False
    return "." in host.strip(".") and "@" not in parts.netloc


def _whole_text_pattern(validator, pattern, value, schema):
    """Match to the very end. Python's own "$" would ignore a final line break."""
    if isinstance(value, str) and not re.search(re.sub(r"\$$", r"\\Z", pattern), value):
        yield ValidationError(f"{value!r} does not match")


_Validator = validators.extend(Draft202012Validator, {"pattern": _whole_text_pattern})


@lru_cache(maxsize=None)
def _schema_validator(name: str):
    schema = read_json(SCHEMA_FILE)
    return _Validator(
        {"$ref": f"#/$defs/{name}", "$defs": schema["$defs"]}, format_checker=_formats
    )


@lru_cache(maxsize=None)
def allowed_values(name: str) -> tuple[str, ...]:
    return tuple(read_json(SCHEMA_FILE)["$defs"][name]["enum"])


# How to name one entry of each list.
_ENTRY = {
    "global_brief": "Global brief item", "news_facts": "News fact",
    "analysis": "Analysis paragraph", "scenarios": "Scenario", "actions": "Action",
    "responses": "Response", "sources": "Source", "paragraphs": "paragraph",
    "indicators": "indicator", "rows": "row", "columns": "column",
    "source_ids": "source ID", "secondary_topics": "Secondary topic",
}


# How to name the parts that are not lists.
_PART = {"forecast": "The forecast", "data_table": "The data table", "counterargument": "The counterargument"}


def place(path: Iterable[Any], data: Any) -> str:
    """Turn a position such as analysis > 2 > text into "Analysis paragraph 3, "text"."""
    parts: list[str] = []
    current = data
    pending = ""
    for step in path:
        if isinstance(step, int):
            label = _ENTRY.get(pending, "cell" if pending == "row" else "Entry")
            words = f"{label} {step + 1}"
            current = current[step] if isinstance(current, list) else None
            if isinstance(current, dict):
                name = current.get("id") or current.get("forecast_id")
                if isinstance(name, str) and name.strip():
                    words += f" ({show(name, 45)[1:-1]})"
            parts.append(words)
            pending = "row" if pending == "rows" else ""
        else:
            if pending:
                parts.append(_PART.get(pending, f'"{pending}"'))
            pending = str(step)
            current = current.get(step) if isinstance(current, dict) else None
    if pending and pending != "row":
        parts.append(f'"{pending}"')
    return ", ".join(parts)


_TYPE_WORDS = {
    "string": "text inside quotation marks",
    "integer": "a whole number without quotation marks",
    "number": "a number without quotation marks",
    "array": "a list inside square brackets [ ]",
    "object": "a group of fields inside braces { }",
    "null": "null",
}

_MISSING_FIX = {
    "deadline": 'Add a "deadline" date, such as "2027-06-30".',
    "probability": 'Add a "probability" from 1 to 99, such as 60.',
    "verification": 'Add "verification" with the value CONFIRMED, SINGLE-SOURCE, or DISPUTED.',
    "kind": 'Add "kind" with the value fact, assessment, or speculation.',
}


def _explain(error: ValidationError, data: Any) -> list[tuple[str, str]]:
    """Turn one technical error into (message, fix) pairs in plain English."""
    rule, value, limit = error.validator, error.instance, error.validator_value
    path = list(error.absolute_path)
    where = place(path, data)
    name = path[-1] if path and isinstance(path[-1], str) else ""
    start = f"{where} " if where else "The file "

    if rule == "required":
        missing = error.message.split("' is a required property")[0].lstrip("'")
        owner = _PART.get(name, where) if len(path) == 1 else where or "The file"
        fix = _MISSING_FIX.get(missing, f'Add the "{missing}" field.')
        if missing == "source_ids":
            fix = 'Add "source_ids" with at least one source ID, such as "source_ids": ["s1"].'
            if "kind" in error.schema["properties"] or name == "counterargument":
                fix = 'Add "source_ids". If this part cites nothing, write "source_ids": [].'
        return [(f'{owner} has no "{missing}".', fix)]

    if rule == "additionalProperties":
        allowed = list(error.schema["properties"])
        found = []
        for extra in value:
            if extra in allowed:
                continue
            unused = [option for option in allowed if option not in value]
            close = difflib.get_close_matches(extra, unused, n=1, cutoff=0.6)
            fix = f'Did you mean "{close[0]}"?' if close else "Delete it."
            found.append((f"{where or 'The file'} has an unknown field, {show(extra)}.", fix))
        return found

    if rule == "enum":
        options = [str(option) for option in limit]
        close = difflib.get_close_matches(str(value), options, n=1, cutoff=0.6)
        fix = f"Use one of these exactly: {join_words(options, 'or')}."
        if close:
            fix = f"Did you mean {close[0]}? " + fix
        if tuple(options) == allowed_values("model"):
            return [(f"{start}is {show(value)}, which is not one of our models.", fix)]
        return [(f"{start}has a value that is not allowed: {show(value)}.", fix)]

    if rule == "const":
        return [(f"{start}can only have the value {str(limit).lower()}.", "Correct it or delete the line.")]

    if rule == "type":
        if name == "probability":
            return [(f"{start}is {show(value)}.", "Write a whole number from 1 to 99, such as 60 for 60 percent.")]
        kinds = [limit] if isinstance(limit, str) else list(limit)
        return [(f"{start}has the wrong kind of value.", f"It should be {join_words([_TYPE_WORDS.get(k, k) for k in kinds], 'or')}.")]

    if rule in ("minimum", "maximum"):
        return [(f"{start}is {value}.", "Write a whole number from 1 to 99, such as 60 for 60 percent.")]

    if rule in ("minItems", "maxItems"):
        if name == "source_ids":
            owner = "The data table" if path[0] == "data_table" else place(path[:-1], data)
            return [(f"{owner} cites no source.", "Add at least one source ID.")]
        low, high = error.schema.get("minItems"), error.schema.get("maxItems")
        if low is not None and low == high:
            need = f"exactly {low}"
        elif rule == "minItems":
            need = f"at least {low}"
        else:
            need = f"no more than {high}"
        return [(f"{start}has {len(value)} {'entry' if len(value) == 1 else 'entries'} but needs {need}.", "")]

    if rule == "uniqueItems":
        return [(f"{start}lists the same entry more than once.", "Delete the repeated one.")]

    if rule == "minLength" or (rule == "pattern" and isinstance(value, str) and not value.strip()):
        return [(f"{start}is empty.", "Write something, or delete this optional field." if name == "calculation" else "Write something here.")]

    if rule in ("pattern", "format"):
        problem = error.schema.get("x-problem", "is not written correctly")
        return [(f"{start}{problem}.", f"It now reads {show(value)}.")]

    return [(f"{start}is not valid.", "Compare it with SCHEMA.md.")]


def check_format(data: Any, schema_name: str, file: str, report: Report) -> bool:
    """Compare a file with one format. Return True when it matches."""
    errors = sorted(
        _schema_validator(schema_name).iter_errors(data),
        key=lambda error: [(isinstance(step, str), step if isinstance(step, int) else 0, str(step))
                           for step in error.absolute_path],
    )
    for error in errors:
        for message, fix in _explain(error, data):
            report.error(file, message, fix)
    return not errors


# --------------------------------------------------------------------------
# Step 2: do the parts of one issue agree with each other?
# --------------------------------------------------------------------------

def check_issue(issue: Any, name: str, file: str, report: Report, *,
                sample: bool = False, today: date | None = None) -> bool:
    """Run every check that needs only this one issue. Return True if it passed."""
    before = len(report.errors)
    today = today or today_utc()

    if not isinstance(issue, dict):
        report.error(file, "The file must hold one issue inside braces { }.")
        return False

    kind = issue.get("type")
    if kind not in ("full", "brief", "withdrawn"):
        found = f"It now reads {show(kind)}." if "type" in issue else "The field is missing."
        report.error(file, 'The "type" must be "full", "brief", or "withdrawn".',
                     f"{found} The rest of the file was not checked, because the type decides which fields are needed.")
        return False

    check_format(issue, f"{kind}_issue", file, report)

    _check_date(issue, name, file, report, today)
    _check_sample_mark(issue, file, report, sample)
    if kind == "withdrawn":
        _check_withdrawal(issue, file, report, today)
        return len(report.errors) == before
    _check_topics(issue, file, report)
    _check_sources(issue, file, report)
    _check_verification(issue, file, report)
    if kind == "full":
        _check_facts(issue, file, report)
        _check_table(issue, file, report)
        _check_scenarios(issue, file, report)
        _check_responders(issue, file, report)
        _check_forecast_deadline(issue, file, report)
    if not sample:
        _editorial_reminders(issue, file, report)
    return len(report.errors) == before


def _check_date(issue, name, file, report, today) -> None:
    inside = issue.get("date")
    if parse_date(name) is None:
        report.error(file, "The file name is not a real calendar date.", "Use YYYY-MM-DD.json, such as 2027-01-05.json.")
        return
    if parse_date(inside) is None:
        return  # already reported by the format check
    if inside != name:
        report.error(file, f"The file name says {name}, but the date inside says {inside}.", "Make them the same.")
    if parse_date(inside) > today + timedelta(days=1):
        report.error(file, f"The date {inside} is in the future.", "An issue can be dated tomorrow at the latest. Check the year and month.")


def _check_sample_mark(issue, file, report, sample) -> None:
    marked = issue.get("sample") is True
    if sample and not marked:
        report.error(file, "This file is in content/samples but is not marked as a sample.", 'Add "sample": true.')
    if not sample and "sample" in issue:
        report.error(file, "This is a sample issue, so it can never be published.", "Keep it in content/samples, or delete it.")


def _check_withdrawal(issue, file, report, today) -> None:
    """An article that was taken down keeps only its date, the reason, and its forecast."""
    made, taken_down = parse_date(issue.get("date")), parse_date(issue.get("withdrawn_on"))
    if made and taken_down and taken_down < made:
        report.error(file, f"The article was withdrawn on {taken_down}, before its own date ({made}).", "Check the dates.")
    if taken_down and taken_down > today + timedelta(days=1):
        report.error(file, f'The date in "withdrawn_on", {taken_down}, is in the future.', "Check the date.")
    if "forecast" in issue and "lead_model" not in issue:
        report.error(file, "The forecast has no author.", 'Put the "lead_model" of the issue back.')
    _check_forecast_deadline(issue, file, report)


def _check_topics(issue, file, report) -> None:
    primary, secondary = issue.get("primary_topic"), issue.get("secondary_topics")
    if isinstance(secondary, list) and primary is not None and primary in secondary:
        report.error(file, f"{show(primary)} is both the primary topic and a secondary topic.", "Delete it from secondary_topics.")
    if secondary and primary is None and issue.get("type") == "brief":
        report.error(file, "This brief has secondary topics but no primary topic.", "Add a primary_topic, or delete secondary_topics.")


def _check_sources(issue, file, report) -> None:
    listed: set[str] = set()
    for number, source in dict_items(issue.get("sources")):
        source_id = source.get("id")
        if not isinstance(source_id, str):
            continue
        if source_id in listed:
            report.error(file, f"Two sources share the ID {show(source_id)}.", "Give each source its own ID.")
        listed.add(source_id)

    used: set[str] = set()
    for where, block in cited_blocks(issue):
        for source_id in source_ids(block):
            used.add(source_id)
            if source_id not in listed:
                report.error(file, f"{where} cites source {show(source_id)}, which is not in the source list.",
                             "Add that source to \"sources\", or correct the ID.")

    for number, source in dict_items(issue.get("sources")):
        source_id = source.get("id")
        if isinstance(source_id, str) and source_id not in used:
            report.error(file, f"Source {show(source_id)} ({show(source.get('outlet', 'no outlet'))}) is listed but never used.",
                         "Cite it where it supports a claim, or delete it from the list.")


def _check_verification(issue, file, report) -> None:
    sources = {source["id"]: source for _, source in dict_items(issue.get("sources"))
               if isinstance(source.get("id"), str)}
    for where, block in cited_blocks(issue):
        if block.get("verification") != "CONFIRMED":
            continue
        cited = [sources[i] for i in dict.fromkeys(source_ids(block)) if i in sources]
        if not cited or any(source.get("type") == "primary" for source in cited):
            continue
        fix = "Add a second independent source, cite a primary document, or change the label to SINGLE-SOURCE."
        outlets = {str(source.get("outlet", "")).strip().casefold() for source in cited}
        if len(cited) == 1:
            report.error(file, f"{where} is marked CONFIRMED but cites only one source "
                               f"({show(cited[0].get('outlet', ''))}), which is not a primary document.", fix)
        elif len(outlets) == 1:
            report.error(file, f"{where} is marked CONFIRMED, but its {len(cited)} sources all come from "
                               f"{show(cited[0].get('outlet', ''))}, so they count as one.", fix)


def _check_facts(issue, file, report) -> None:
    for where, block in cited_blocks(issue):
        if block.get("kind") == "fact" and not source_ids(block):
            report.error(file, f"{where} is marked as fact but cites no source.",
                         "Add a source ID, or change the kind to assessment or speculation.")


def _check_table(issue, file, report) -> None:
    table = issue.get("data_table")
    if not isinstance(table, dict):
        return
    columns, rows = table.get("columns"), table.get("rows")
    if not isinstance(columns, list) or not isinstance(rows, list):
        return
    even = True
    for number, row in enumerate(rows, start=1):
        if isinstance(row, list) and len(row) != len(columns):
            even = False
            report.error(file, f"Row {number} of the data table has {len(row)} cells, but there are {len(columns)} columns.",
                         "Every row needs one cell per column. Use null for a missing number.")
    chart = table.get("chart")
    if not isinstance(chart, dict) or not even:
        return
    for key in ("label_column", "value_column"):
        wanted = chart.get(key)
        if isinstance(wanted, str) and wanted not in columns:
            report.error(file, f"The chart's {key} is {show(wanted)}, but the table has no column with that name.",
                         f"Use one of these: {join_words([show(c) for c in columns], 'or')}.")
            return
    value_column = chart.get("value_column")
    if value_column in columns:
        position = columns.index(value_column)
        values = [row[position] for row in rows if isinstance(row, list)]
        good = all(isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 for v in values)
        if not good or not any(values):
            report.error(file, f"The chart cannot be drawn from the column {show(value_column)}.",
                         "Every cell in it must be a number of zero or more, without quotation marks.")


def _whole_number(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and value == int(value)


def _check_scenarios(issue, file, report) -> None:
    chances = [scenario.get("probability") for _, scenario in dict_items(issue.get("scenarios"))]
    if chances and all(_whole_number(chance) for chance in chances) and sum(chances) != 100:
        parts = " + ".join(str(int(chance)) for chance in chances)
        report.error(file, f"The scenario probabilities add up to {int(sum(chances))}, not 100 ({parts}).",
                     "Adjust them so that they total exactly 100.")


def _check_responders(issue, file, report) -> None:
    lead = issue.get("lead_model")
    responders = [response.get("model") for _, response in dict_items(issue.get("responses"))]
    if lead is not None and lead in responders:
        report.error(file, f"{show(lead)[1:-1]} is the lead author and also wrote a response.",
                     "Choose a different model for the response.")
    known = [model for model in responders if isinstance(model, str)]
    if len(known) == 2 and known[0] == known[1] and known[0] != lead:
        report.error(file, f"Both responses are by {show(known[0])[1:-1]}.", "The two responses must come from two different models.")


def _check_forecast_deadline(issue, file, report) -> None:
    forecast = issue.get("forecast")
    if not isinstance(forecast, dict):
        return
    made, due = parse_date(issue.get("date")), parse_date(forecast.get("deadline"))
    if made and due and due <= made:
        report.error(file, f"The forecast deadline, {due}, is not after the issue date, {made}.", "Choose a later deadline.")


# --------------------------------------------------------------------------
# Editorial reminders: warnings only
# --------------------------------------------------------------------------

_MARKUP = re.compile(r"</?[a-zA-Z][^<>]*>|\*\*[^*]+\*\*|\[[^\]]+\]\(https?:[^)]*\)")
_QUOTE = re.compile("\u201c([^\u201c\u201d]+)\u201d|(?<!\\w)\"([^\"]+)\"(?!\\w)")


def _all_texts(value: Any, key: str = "") -> Iterable[str]:
    if isinstance(value, str):
        if key not in ("url", "title", "outlet", "id", "date", "deadline"):
            yield value
    elif isinstance(value, dict):
        for name, item in value.items():
            yield from _all_texts(item, name)
    elif isinstance(value, list):
        for item in value:
            yield from _all_texts(item, key)


def length_reminders(issue: dict) -> list[str]:
    """Compare lengths with the limits in EDITORIAL.md."""
    found = []
    if issue.get("type") != "full":
        return found
    analysis = [paragraph for _, paragraph in dict_items(issue.get("analysis"))]
    words = count_words(*(paragraph.get("text") for paragraph in analysis))
    if not 1200 <= words <= 1600:
        found.append(f"The lead analysis has {words:,} words. The target is 1,200-1,600.")
    headings = [paragraph["heading"] for paragraph in analysis if isinstance(paragraph.get("heading"), str)]
    if not 3 <= len(headings) <= 5:
        found.append(f"The lead analysis has {plural(len(headings), 'subheading')}. The target is 3 to 5.")
    for heading in headings:
        if len(heading) > 60:
            found.append(f"The subheading {show(heading)} has {len(heading)} characters. Under 60 reads better.")
    for number, response in dict_items(issue.get("responses")):
        words = count_words(*(p.get("text") for _, p in dict_items(response.get("paragraphs"))))
        if not 200 <= words <= 250:
            found.append(f"Response {number} has {words} words. The target is 200-250.")
    words = count_words(issue.get("editor_note"))
    if words > 100:
        found.append(f"The editor's note has {words} words. The maximum is 100.")
    return found


def _text_reminders(issue, file, report) -> None:
    """Reminders for the texts themselves, in either language."""
    headline = issue.get("headline")
    if isinstance(headline, str) and len(headline) > 110:
        report.warning(file, f"The headline has {len(headline)} characters. Under 110 reads better.")
    for text in _all_texts(issue):
        if _MARKUP.search(text):
            report.warning(file, f"This text contains HTML or Markdown codes: {show(text)}.",
                           "Readers will see the codes as plain characters. Delete them.")
        for match in _QUOTE.finditer(text):
            words = count_words(match.group(1) or match.group(2))
            if words >= 15:
                report.warning(file, f"A direct quote has {words} words. The limit is under 15: {show(match.group(0))}.",
                               "Paraphrase it.")


def _editorial_reminders(issue, file, report) -> None:
    for message in length_reminders(issue):
        report.warning(file, message)
    _text_reminders(issue, file, report)
    made = parse_date(issue.get("date"))
    for number, source in dict_items(issue.get("sources")):
        published = parse_date(source.get("date"))
        if made and published and published > made + timedelta(days=1):
            report.warning(file, f"Source {number} ({show(source.get('id', ''))[1:-1]}) is dated {published}, which is after the issue date.",
                           "Check the date.")


# --------------------------------------------------------------------------
# The Turkish file of an issue: does it fit the English one?
# --------------------------------------------------------------------------

def check_turkish(words: Any, issue: dict, name: str, file: str, report: Report, *, sample: bool = False) -> bool:
    """Compare a Turkish file with its English issue, which has no problems. Return True if they fit together."""
    before = len(report.errors)
    if not isinstance(words, dict):
        report.error(file, "The file must hold the Turkish words inside braces { }.")
        return False
    if issue["type"] == "withdrawn" and "headline" in words:
        report.error(file, "The article was withdrawn, but this file still has its Turkish text.",
                     'Keep only "date", "reason", and "forecast", as SCHEMA.md explains.')
        return False
    if not check_format(words, f"turkish_{issue['type']}_issue", file, report):
        return False
    if words["date"] != name:
        report.error(file, f"The file name says {name}, but the date inside says {words['date']}.", "Make them the same.")
    _check_same_parts(words_of(issue), words, file, report)
    if len(report.errors) > before:
        return False
    if not sample:
        _text_reminders(words, file, report)
        _translation_reminders(words_of(issue), words, file, report)
    return True


def _check_same_parts(english: Any, turkish: Any, file: str, report: Report, path: tuple = ()) -> None:
    """Every English part needs its Turkish part, in the same place. The numbers in the table stay the same."""
    where = place(path, None)
    if isinstance(english, dict):
        owner = _PART.get(path[0], where) if len(path) == 1 else where or "The file"
        for name in dict.fromkeys([*english, *turkish]):
            if name == "date":
                continue
            if name not in turkish:
                report.error(file, f'{owner} has no "{name}", but the English file has one.', "Add its Turkish text.")
            elif name not in english:
                report.error(file, f'{owner} has a "{name}", but the English file has none.', "Delete it, or add it to the English file too.")
            else:
                _check_same_parts(english[name], turkish[name], file, report, (*path, name))
    elif isinstance(english, list):
        if len(turkish) != len(english):
            count = f"{len(turkish)} {'entry' if len(turkish) == 1 else 'entries'}"
            report.error(file, f"{where} has {count}, but the English file has {len(english)}.",
                         "Each English entry needs one Turkish entry, in the same order.")
            return
        for number, item in enumerate(english):
            _check_same_parts(item, turkish[number], file, report, (*path, number))
    elif isinstance(english, str) != isinstance(turkish, str) or not isinstance(english, str) and turkish != english:
        ours, theirs = (json.dumps(value, ensure_ascii=False) for value in (turkish, english))  # with quotation marks only for words
        report.error(file, f"{where} is {ours}, but the English file has {theirs}.",
                     "Translate words only. Copy a number or null exactly as it is, without quotation marks.")


def _translation_reminders(english: dict, turkish: dict, file: str, report: Report) -> None:
    """Point at places where the two versions may say different things."""
    for path, text, translation in text_pairs(english, turkish):
        where = place(path, None)
        if translation.casefold() == text.casefold():
            if count_words(text) >= 4:
                report.warning(file, f"{where} is the same in both files: {show(translation)}.", "Write its Turkish text.")
            continue
        ours, theirs = numbers_in(text, ENGLISH), numbers_in(translation, TURKISH)
        only_english = {number: ours[number] for number in ours if number not in theirs}
        only_turkish = {number: theirs[number] for number in theirs if number not in ours}
        one_sided = not only_english or not only_turkish
        if one_sided and all(number <= 12 and number == int(number) for number in {**only_english, **only_turkish}):
            pass  # a small number that is probably written as a word in the other language
        else:
            found = [f"{join_words(numbers.values())} only in {language}"
                     for numbers, language in ((only_english, "English"), (only_turkish, "Turkish")) if numbers]
            report.warning(file, f"{where} does not have the same numbers in both files: {join_words(found)}.",
                           "Check the translation.")
        if len(text) >= 80 and not 0.6 <= len(translation) / len(text) <= 1.7:
            size = "shorter" if len(translation) < len(text) else "longer"
            report.warning(file, f"{where} is much {size} than the English text.", "Nothing may be left out or added.")


# --------------------------------------------------------------------------
# Step 3: do the files agree with each other?
# --------------------------------------------------------------------------

def check_folder(root: Path, report: Report) -> None:
    """Catch files that would be silently ignored because of their name."""
    for folder, extra in (
        ("content", {".gitkeep"}),
        ("content/samples", {".gitkeep", "forecast_outcomes.json", "corrections.json"}),
    ):
        path = root / folder
        if not path.is_dir():
            continue
        for item in sorted(path.iterdir()):
            file = f"{folder}/{item.name}"
            if item.is_dir():
                if file != "content/samples":
                    report.error(file, "This folder does not belong here.", "Issue files go directly in the content folder.")
            elif item.name in extra or item.name in (".DS_Store", "Thumbs.db", "desktop.ini"):
                continue
            elif not any(item.name.endswith(end) and DATE_NAME.fullmatch(item.name.removesuffix(end)) for end in (".json", TURKISH_END)):
                report.error(file, "The file name is not correct, so this file would be ignored.",
                             "Name it YYYY-MM-DD.json, such as 2027-01-05.json. Its Turkish file is 2027-01-05.tr.json.")


def _load(root: Path, file: str, report: Report, *, required: bool = True) -> Any:
    if not required and not (root / file).exists():
        return []
    try:
        data = read_json(root / file)
    except FileProblem as problem:
        report.error(file, str(problem))
        return None
    if data is None:
        report.error(file, 'The file holds only the word "null".', "Copy the whole text into it again.")
    return data


def _load_issues(root: Path, report: Report, *, samples: bool, today: date) -> tuple[dict[str, dict], set[str]]:
    """Check every issue. Return the readable ones, plus the names of all files found."""
    readable: dict[str, dict] = {}
    names: set[str] = set()
    for path in issue_files(root, samples=samples):
        file = path.relative_to(root).as_posix()
        names.add(path.stem)
        issue = _load(root, file, report)
        if issue is None:
            continue
        check_issue(issue, path.stem, file, report, sample=samples, today=today)
        if isinstance(issue, dict):
            readable[path.stem] = issue
    return readable, names


def _load_turkish(root: Path, report: Report, issues: dict[str, dict], names: set[str], *, samples: bool) -> tuple[dict[str, dict], set[str]]:
    """Check every Turkish file. Return the good ones, plus the names of all files found."""
    good: dict[str, dict] = {}
    found: set[str] = set()
    for path in issue_files(root, samples=samples, end=TURKISH_END):
        file, name = path.relative_to(root).as_posix(), path.name.removesuffix(TURKISH_END)
        found.add(name)
        words = _load(root, file, report)
        if name not in names:
            report.error(file, f"There is no English file for this issue, {name}.json.",
                         "Add the English file, or correct the date in the name of this one.")
        elif words is not None and name in issues and not _has_problems(report, file.replace(TURKISH_END, ".json")):
            if check_turkish(words, issues[name], name, file, report, sample=samples):
                good[name] = words
    return good, found


def _has_problems(report: Report, file: str) -> bool:
    return any(finding.file == file for finding in report.errors)


def _untranslated(issues: Iterable[str], found: set[str], changes: dict[str, str] | None, report: Report) -> None:
    """A new issue should come in both languages. Older ones may get their Turkish file later."""
    waiting = []
    for name in issues:
        if name in found:
            continue
        if changes is not None and f"content/{name}.json" in changes:
            report.warning(f"content/{name}.json", "This issue has no Turkish file. The Turkish pages will show its English text.",
                           f"Add content/{name}{TURKISH_END}.")
        else:
            waiting.append(name)
    if waiting:
        report.note(f"Issues without a Turkish file: {', '.join(waiting)}.")


def _missing_turkish(entries: list[dict], names: tuple[str, ...], owner: str, file: str, report: Report) -> None:
    """Remind of the Turkish texts in the corrections log and in the forecast results."""
    for entry in entries:
        missing = [f'"{name}_tr"' for name in names if f"{name}_tr" not in entry]
        if missing:
            report.warning(file, f"The entry for {entry[owner]} has no {join_words(missing, 'or')}. The Turkish pages will show its English text.",
                           "Add the Turkish text.")


def forecast_table(issues: dict[str, dict]) -> dict[str, dict]:
    """Collect every forecast by ID, with the date and the author it belongs to."""
    table = {}
    for name, issue in issues.items():
        forecast = issue.get("forecast")
        if isinstance(forecast, dict) and isinstance(forecast.get("id"), str):
            table.setdefault(forecast["id"], {
                "statement": forecast.get("statement"),
                "probability": forecast.get("probability"),
                "deadline": forecast.get("deadline"),
                "lead_model": issue.get("lead_model"),
                "issue": name,
            })
    return table


def _check_forecast_ids(issues: dict[str, dict], folder: str, report: Report) -> None:
    owners: dict[str, str] = {}
    for name in sorted(issues):
        forecast = issues[name].get("forecast")
        if not isinstance(forecast, dict) or not isinstance(forecast.get("id"), str):
            continue
        forecast_id = forecast["id"]
        if forecast_id in owners:
            report.error(f"{folder}/{name}.json",
                         f"The forecast ID {show(forecast_id)[1:-1]} is already in use by the issue of {owners[forecast_id]}.",
                         f"Give this forecast its own ID, such as F-{name}.")
        else:
            owners[forecast_id] = name


def _check_outcomes(outcomes: Any, issues: dict[str, dict], file: str, report: Report, today: date) -> list[dict]:
    if outcomes is None or not check_format(outcomes, "forecast_outcomes", file, report):
        return []
    forecasts = forecast_table(issues)
    seen: set[str] = set()
    for outcome in outcomes:
        forecast_id = outcome["forecast_id"]
        if forecast_id in seen:
            report.error(file, f"The forecast {forecast_id} has two outcomes.", "Keep one and delete the other.")
        seen.add(forecast_id)
        if forecast_id not in forecasts:
            report.error(file, f"There is no forecast with the ID {forecast_id}.",
                         "The ID is in the issue's file. It is usually F- and the issue date, such as F-2027-01-05.")
            continue
        if outcome["outcome"] != "unresolved" and "source_url" not in outcome:
            report.error(file, f"The outcome for {forecast_id} has no \"source_url\".",
                         "Add a link that shows what happened. Only an unresolved forecast can go without one.")
        resolved, made = parse_date(outcome["date_resolved"]), parse_date(forecasts[forecast_id]["issue"])
        if resolved and made and resolved < made:
            report.error(file, f"The outcome for {forecast_id} is dated {resolved}, before the forecast was made ({made}).", "Check the date.")
        if resolved and resolved > today + timedelta(days=1):
            report.error(file, f"The outcome for {forecast_id} is dated {resolved}, which is in the future.", "Check the date.")
    return outcomes


def _check_corrections(corrections: Any, names: set[str], issues: dict[str, dict], file: str, report: Report) -> list[dict]:
    if corrections is None or not check_format(corrections, "corrections", file, report):
        return []
    for entry in corrections:
        if entry["issue"] not in names:
            report.error(file, f"A correction refers to the issue of {entry['issue']}, but there is no such issue.", "Check the date in \"issue\".")
        elif entry["date"] < entry["issue"]:
            report.error(file, f"A correction dated {entry['date']} is older than the issue it corrects ({entry['issue']}).", "Check the dates.")
    return corrections


def _check_reference_data(data: Any, schema_name: str, value_name: str, file: str, report: Report) -> list[dict]:
    """models.json and topics.json must list every model and topic exactly once."""
    if data is None or not check_format(data, schema_name, file, report):
        return []
    names = [entry["name"] for entry in data]
    for expected in allowed_values(value_name):
        if names.count(expected) != 1:
            report.error(file, f"{expected} must appear exactly once.", f"It appears {names.count(expected)} times.")
    return data


def _due_forecasts(issues: dict[str, dict], outcomes: list[dict], report: Report, today: date) -> None:
    done = {outcome["forecast_id"] for outcome in outcomes}
    for forecast_id, forecast in forecast_table(issues).items():
        due = parse_date(forecast["deadline"])
        if due and due < today and forecast_id not in done:
            report.note(f"The forecast {forecast_id} was due on {due}. Record its outcome in {OUTCOMES_FILE}.")


def check_settings(config: Config, repository: str, report: Report) -> None:
    """On GitHub, make sure the example settings were replaced. A wrong address would break every page."""
    owner, _, name = repository.partition("/")
    home = f"{owner.lower()}.github.io"
    address = f"https://{home}" if name.lower() == home else f"https://{home}/{name}"
    given = urlsplit(config.base_url)
    if given.hostname.endswith(".github.io") and f"{given.scheme}://{given.netloc.lower()}{given.path}" != address:
        report.error("config.yaml", f"The base_url is {show(config.base_url)}, but this site will be at {show(address)}. Its pages would not work.",
                     f'Change the line to  base_url: "{address}"')
    if config.contact_email.endswith("@example.com"):
        report.error("config.yaml", f"The contact_email is still the example, {show(config.contact_email)}.",
                     "Write the public address that readers may use, or leave it empty.")


# --------------------------------------------------------------------------
# Step 4: compare with what is already published
# --------------------------------------------------------------------------

def _git(root: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def find_base(root: Path, requested: str | None, report: Report) -> str | None:
    """Work out which version counts as "already published"."""
    top = _git(root, "rev-parse", "--show-toplevel")
    inside = top is not None and Path(top.strip()).resolve() == root.resolve()
    if requested:
        if NO_COMMIT.fullmatch(requested):
            report.note("This is the first upload, so there is no earlier version to compare with.")
            return None
        commit = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{requested}^{{commit}}") if inside else None
        if commit is None:
            report.error("(project)", f"The published version {show(requested)} could not be found, so published forecasts could not be protected.",
                         "This is a setup problem, not a problem with the issue. See the README.")
            return None
        return commit.strip()
    if inside:
        for name in ("origin/main", "main"):
            commit = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}")
            if commit:
                return commit.strip()
    report.note("There is no published version to compare with yet, so the check for altered forecasts was skipped.")
    return None


def changed_files(root: Path, base: str) -> dict[str, str]:
    """Files in content and data that differ from the published version: name -> A, M, or D."""
    changes: dict[str, str] = {}
    listing = _git(root, "diff", "--name-status", "--no-renames", "-z", base, "--", "content", "data") or ""
    fields = listing.split("\0")
    for status, name in zip(fields[::2], fields[1::2]):
        changes[name] = "M" if status == "T" else status[:1]
    for name in (_git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", "content", "data") or "").split("\0"):
        if name:
            changes.setdefault(name, "A")
    return changes


def _published(root: Path, base: str, file: str) -> Any:
    text = _git(root, "show", f"{base}:{file}")
    if text is None:
        return None
    try:
        return parse_json(text.removeprefix("\ufeff"))
    except FileProblem:
        return None


def _first_published(root: Path, base: str, file: str) -> Any:
    """The issue as it was on the day it went live, even if somebody changed it later."""
    versions = (_git(root, "log", "--first-parent", "--format=%H", base, "--", file) or "").split()
    return _published(root, versions[-1], file) if versions else None


_FORECAST_WORDS = {
    "statement": "statement", "probability": "probability", "deadline": "deadline",
    "lead_model": "author", "issue": "issue date",
}


def check_history(root: Path, base: str, changes: dict[str, str], content: Content, report: Report,
                  unreadable: set[str] = frozenset()) -> None:
    """A published forecast can never be altered or removed."""
    current = forecast_table(content.issues)
    old_issues = {}
    for file, status in changes.items():
        path = Path(file)
        if status == "A" or path.parent.as_posix() != "content" or not DATE_NAME.fullmatch(path.stem):
            continue
        old = _published(root, base, file)
        if isinstance(old, dict):
            old_issues[path.stem] = old

    for forecast_id, old in forecast_table(old_issues).items():
        if old["issue"] in unreadable:
            continue  # the broken file has already been reported
        file = f"content/{old['issue']}.json"
        new = current.get(forecast_id)
        if new == old:
            continue
        first = _first_published(root, base, file)
        now = {old["issue"]: content.issues.get(old["issue"], {})}
        if isinstance(first, dict) and forecast_table({old["issue"]: first}) == forecast_table(now):
            report.warning(file, "The forecast was put back to the way it was first published.", "Someone had changed it since then.")
            continue
        if new is None:
            report.error(file, f"The published forecast {forecast_id} was removed or given a new ID.",
                         "Published forecasts are permanent. Put it back exactly as it was. SCHEMA.md explains how to take an article down.")
            continue
        for key, word in _FORECAST_WORDS.items():
            if old[key] == new[key]:
                continue
            if key == "statement" and new[key] is None and content.issues[new["issue"]].get("type") == "withdrawn":
                report.warning(file, f"The statement of the published forecast {forecast_id} was taken down with its article.",
                               "Do this only if the statement itself is the problem.")
                continue
            report.error(file, f"The {word} of the published forecast {forecast_id} was changed from {show(old[key])} to {show(new[key])}.",
                         "Published forecasts are permanent. Put it back exactly as it was.")

    old_outcomes = _published(root, base, OUTCOMES_FILE) if OUTCOMES_FILE in changes else None
    if isinstance(old_outcomes, list):
        now = {entry["forecast_id"]: entry for entry in content.outcomes}
        for _, entry in dict_items(old_outcomes):
            forecast_id, result = entry.get("forecast_id"), show(entry.get("outcome"))[1:-1]
            if forecast_id not in now:
                report.error(OUTCOMES_FILE, f"The recorded outcome of forecast {show(forecast_id)[1:-1]} ({result}) was removed.",
                             "Recorded outcomes are permanent. Put it back.")
            elif now[forecast_id]["outcome"] != result:
                report.warning(OUTCOMES_FILE, f"The outcome of forecast {forecast_id} changed from {result} to {now[forecast_id]['outcome']}.",
                               "Make sure the explanation says why.")

    old_log = _published(root, base, CORRECTIONS_FILE) if CORRECTIONS_FILE in changes else None
    if isinstance(old_log, list):
        for _, entry in dict_items(old_log):
            if entry not in content.corrections:
                report.warning(CORRECTIONS_FILE, f"The published correction of {show(entry.get('date', ''))[1:-1]} was changed or removed.",
                               "The log is public. Change an entry only to fix a mistake in it.")

    logged = {entry["issue"] for entry in content.corrections if not isinstance(old_log, list) or entry not in old_log}
    if CORRECTIONS_FILE not in changes:
        logged = set()
    for name, old in old_issues.items():
        file, new = f"content/{name}.json", content.issues.get(name)
        if changes[file] == "D":
            report.warning(file, "A published issue was deleted.", "Links to it will stop working.")
        elif new and new.get("type") == "withdrawn":
            if old.get("type") != "withdrawn":
                report.note(f"The article of {name} is withdrawn. Its pages will show only a short notice.")
        elif new != old and name not in logged:
            report.warning(file, "A published issue was changed, but no correction was logged.",
                           f"If this fixes an error, add an entry to {CORRECTIONS_FILE}.")
        turkish = f"content/{name}{TURKISH_END}"
        if name in content.turkish and turkish not in changes and list(_all_texts(new)) != list(_all_texts(old)):
            report.warning(file, "The English text of a published issue was changed, but its Turkish text was not.",
                           f"If the meaning changed, correct {turkish} too.")

    for file, status in changes.items():
        path = Path(file)
        if status == "A" or path.parent.as_posix() != "content" or not path.name.endswith(TURKISH_END):
            continue
        if status == "D":
            report.warning(file, "The Turkish file of a published issue was deleted.", "The Turkish pages will show the English text.")
            continue
        old, new = _published(root, base, file), content.turkish.get(path.name.removesuffix(TURKISH_END))
        if isinstance(old, dict) and new and new.get("forecast") != old.get("forecast"):
            report.warning(file, f"The Turkish text of a published forecast was changed from {show(old.get('forecast'))} to {show(new.get('forecast'))}.",
                           "Change it only to correct the translation. The meaning must stay the same.")


# --------------------------------------------------------------------------
# Words that no article may contain. The list is in config.yaml.
# --------------------------------------------------------------------------

def _shown_texts(value: Any, path: tuple = ()) -> Iterable[tuple[tuple, str]]:
    """Every text of a file that readers can see, with its place."""
    if isinstance(value, dict):
        for name, item in value.items():
            if name not in ("url", "id", "source_ids", "date", "deadline"):
                yield from _shown_texts(item, (*path, name))
    elif isinstance(value, list):
        for number, item in enumerate(value):
            yield from _shown_texts(item, (*path, number))
    elif isinstance(value, str):
        yield path, value


def check_off_limits(content: Content, words: tuple[str, ...], changes: dict[str, str] | None, report: Report) -> None:
    """Stop a new or changed issue that contains one of the words. Older issues stay as they are."""
    if not words:
        return
    pattern = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, words))})(?!\w)", re.IGNORECASE)
    files = {f"content/{name}{end}": data for end, issues in ((".json", content.issues), (TURKISH_END, content.turkish))
             for name, data in issues.items()}
    for file, data in sorted(files.items()):
        if changes is not None and file not in changes:
            continue
        found = {path: hits for path, text in _shown_texts(data) if (hits := pattern.findall(unicodedata.normalize("NFC", text)))}
        if not found:
            continue
        used = dict.fromkeys(show(hit) for hits in found.values() for hit in hits)
        places = [place(path, data) for path in found]
        more = f"; and {len(places) - 3} more" if len(places) > 3 else ""
        report.error(file, f"The text mentions {join_words(used)}, which is off limits for this site. Look at: {'; '.join(places[:3])}{more}.",
                     "Choose another story. Take out only the mention if the article stays complete and fair without it.")


# --------------------------------------------------------------------------
# Step 5: do the links work?
# --------------------------------------------------------------------------

def collect_links(content: Content, only: set[str] | None, old_outcomes: Any) -> dict[str, list[tuple[str, str]]]:
    """Every link to test: address -> the places that use it."""
    links: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for name, issue in content.issues.items():
        file = f"content/{name}.json"
        if only is not None and file not in only:
            continue
        for _, source in dict_items(issue.get("sources")):
            url = source.get("url")
            if isinstance(url, str) and url.startswith(("http://", "https://")):
                links[url].append((file, f"Source {show(source.get('id', ''))[1:-1]} ({show(source.get('outlet', ''))[1:-1]})"))
    if only is None or OUTCOMES_FILE in only:
        known = old_outcomes if isinstance(old_outcomes, list) else []
        for entry in content.outcomes:
            if "source_url" in entry and entry not in known:
                links[entry["source_url"]].append((OUTCOMES_FILE, f"The outcome for {entry['forecast_id']}"))
    return links


def check_links(links: dict[str, list[tuple[str, str]]], report: Report) -> None:
    results = linkcheck.check_links(links)
    for url, places in links.items():
        result = results[url]
        for file, owner in places:
            if result.level == "error":
                report.error(file, f"{owner}: the link {result.message}. {show(url, 140)[1:-1]}", "Open it in a browser and correct it, or remove the source.")
            elif result.level == "warning":
                report.warning(file, f"{owner}: the link {result.message}. {show(url, 140)[1:-1]}", "Open it in a browser to check.")
    if links:
        report.note(f"Links tested: {len(links)}.")


# --------------------------------------------------------------------------
# Running all the steps
# --------------------------------------------------------------------------

def run(root: Path = ROOT, *, base: str | None = None, links: str = "changed", history: bool = True,
        repository: str | None = None, today: date | None = None) -> tuple[Report, Content]:
    """Check the whole project. "links" is "changed", "all", or "none"."""
    report, content, config = Report(), Content(), None
    today = today or today_utc()

    try:
        config = load_config(root)
        if repository:
            check_settings(config, repository, report)
    except FileProblem as problem:
        report.error("config.yaml", str(problem))

    content.models = _check_reference_data(_load(root, MODELS_FILE, report), "models", "model", MODELS_FILE, report)
    content.topics = _check_reference_data(_load(root, TOPICS_FILE, report), "topics", "topic", TOPICS_FILE, report)

    check_folder(root, report)
    content.issues, names = _load_issues(root, report, samples=False, today=today)
    content.samples, sample_names = _load_issues(root, report, samples=True, today=today)
    content.turkish, turkish_names = _load_turkish(root, report, content.issues, names, samples=False)
    content.sample_turkish, _ = _load_turkish(root, report, content.samples, sample_names, samples=True)
    _check_forecast_ids(content.issues, "content", report)
    _check_forecast_ids(content.samples, "content/samples", report)

    content.outcomes = _check_outcomes(_load(root, OUTCOMES_FILE, report), content.issues, OUTCOMES_FILE, report, today)
    content.corrections = _check_corrections(_load(root, CORRECTIONS_FILE, report), names, content.issues, CORRECTIONS_FILE, report)
    content.sample_outcomes = _check_outcomes(
        _load(root, SAMPLE_OUTCOMES_FILE, report, required=False), content.samples, SAMPLE_OUTCOMES_FILE, report, today)
    content.sample_corrections = _check_corrections(
        _load(root, SAMPLE_CORRECTIONS_FILE, report, required=False), sample_names, content.samples, SAMPLE_CORRECTIONS_FILE, report)
    _missing_turkish(content.outcomes, ("explanation",), "forecast_id", OUTCOMES_FILE, report)
    _missing_turkish(content.corrections, ("what_was_wrong", "what_changed"), "issue", CORRECTIONS_FILE, report)

    _due_forecasts(content.issues, content.outcomes, report, today)

    changes = None
    commit = None
    if history:
        commit = find_base(root, base, report)
        if commit:
            changes = changed_files(root, commit)
            content.changed = [name for name in content.issues if f"content/{name}.json" in changes]
            content.changed_turkish = [name for name in content.turkish if f"content/{name}{TURKISH_END}" in changes]
            check_history(root, commit, changes, content, report, unreadable=names - set(content.issues))
        if config:  # not while the site is built, so an old article never stops a new one
            check_off_limits(content, config.off_limits_words, changes, report)
    _untranslated(content.issues, turkish_names, changes, report)

    if links != "none":
        only = set(changes) if links == "changed" and changes is not None else None
        old_outcomes = _published(root, commit, OUTCOMES_FILE) if commit and only is not None else None
        check_links(collect_links(content, only, old_outcomes), report)

    report.note(f"Issues checked: {len(names)}. Sample issues checked: {len(sample_names)}.")
    return report, content


# --------------------------------------------------------------------------
# Showing the result
# --------------------------------------------------------------------------

def _grouped(findings: list[Finding]) -> dict[str, list[Finding]]:
    groups: dict[str, list[Finding]] = {}
    for finding in findings:
        groups.setdefault(finding.file, []).append(finding)
    return groups


def plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def as_text(report: Report) -> str:
    lines: list[str] = []
    for title, findings in (
        ("PROBLEMS - fix these before publishing", report.errors),
        ("WARNINGS - publishing is still allowed, but please look", report.warnings),
    ):
        if not findings:
            continue
        lines += [title, "=" * len(title)]
        for file, group in _grouped(findings).items():
            lines += ["", f"  {file}"]
            for number, finding in enumerate(group, start=1):
                lines.append(f"    {number}. {finding.message}")
                if finding.fix:
                    lines.append(f"       -> {finding.fix}")
        lines.append("")
    if report.notes:
        lines += [f"Note: {note}" for note in report.notes] + [""]
    if report.errors:
        lines.append(f"FAILED: {plural(len(report.errors), 'problem')} must be fixed. Nothing was published.")
    elif report.warnings:
        lines.append(f"PASSED with {plural(len(report.warnings), 'warning')} to look at.")
    else:
        lines.append("PASSED: no problems found.")
    return "\n".join(lines)


def _github_escape(text: str, *, name: bool = False) -> str:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if name else text


def as_markdown(report: Report) -> str:
    """The summary shown on the GitHub check page."""
    if report.errors:
        lines = [f"## Not ready to publish: {plural(len(report.errors), 'problem')} to fix", ""]
    else:
        lines = ["## The rules check passed", ""]
    for title, findings in (("Problems", report.errors), ("Warnings (publishing is still allowed)", report.warnings)):
        if not findings:
            continue
        lines += [f"### {title}", ""]
        for file, group in _grouped(findings).items():
            lines += [f"**{as_written(file)}**", ""]
            for number, finding in enumerate(group, start=1):
                fix = f" *{as_written(finding.fix)}*" if finding.fix else ""
                lines.append(f"{number}. {as_written(finding.message)}{fix}")
            lines.append("")
    lines += [f"- {as_written(note)}" for note in report.notes]
    return "\n".join(lines) + "\n"


def publish_to_github(report: Report, content: Content) -> None:
    """On GitHub, also show each problem on the pull request itself, and each new issue in readable form."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    for level, findings in (("error", report.errors), ("warning", report.warnings)):
        for finding in findings:
            where = f" file={_github_escape(finding.file, name=True)}" if not finding.file.startswith("(") else ""
            print(f"::{level}{where}::{_github_escape(str(finding))}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as output:
            output.write(as_markdown(report))
            if os.environ.get("GITHUB_EVENT_NAME") == "pull_request" and not report.errors:
                for name in content.changed:
                    output.write(f"\n---\n\n{reading_copy(content.issues[name])}")
                for name in content.changed_turkish:
                    output.write(f"\n---\n\n{reading_copy(with_words(content.issues[name], content.turkish[name]))}")


def safe_console() -> None:
    """Never crash because a window cannot show an unusual character."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check every issue and explain any problem in plain English.")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--skip-links", action="store_true", help="do not visit any website")
    choice.add_argument("--all-links", action="store_true", help="test the links in every issue, not only new ones")
    parser.add_argument("--base", metavar="VERSION", help="the published version to compare with (used by GitHub)")
    options = parser.parse_args(arguments)

    safe_console()
    links = "none" if options.skip_links else "all" if options.all_links else "changed"
    report, content = run(base=options.base, links=links, repository=os.environ.get("GITHUB_REPOSITORY"))
    print(as_text(report))
    publish_to_github(report, content)
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
