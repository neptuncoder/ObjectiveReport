"""Shared helpers for validate.py, build.py, and preview.py.

This file only reads things. It loads the settings, the JSON files, and the
issues, and it explains file problems in plain English.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_FILE = Path(__file__).resolve().parent / "schema.json"

DATE_NAME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class FileProblem(Exception):
    """A file cannot be used. The message is plain English, ready to print."""


# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------

def today_utc() -> date:
    return datetime.now(timezone.utc).date()


def parse_date(value: Any) -> date | None:
    """Return a date for text like 2027-01-05, or None if it is not one."""
    if not isinstance(value, str) or not DATE_NAME.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Reading JSON
# --------------------------------------------------------------------------

_JSON_HINTS = [
    ("Expecting ',' delimiter",
     "A comma or a closing bracket is missing just before this point, or a "
     "quotation mark inside the text needs a backslash in front of it, like \\\"."),
    ("Expecting property name",
     "There is probably an extra comma before a closing brace, or a field name "
     "without quotation marks."),
    ("Illegal trailing comma",
     "There is an extra comma before a closing bracket or brace. Delete it."),
    ("Expecting value",
     "A value is missing here, or there is an extra comma before a closing bracket."),
    ("Expecting ':' delimiter",
     "A colon is missing between a field name and its value."),
    ("Invalid control character",
     "There is a line break or a tab inside quotation marks. Keep each text on one line."),
    ("Unterminated string",
     "A closing quotation mark is missing."),
    ("Extra data",
     "There is extra text after the end of the file's content."),
    ("Invalid \\escape",
     "A backslash is used in a way JSON does not allow. Delete it or write it twice."),
]


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FileProblem(
                f'The field "{key}" appears twice in the same place. Delete one of them.'
            )
        result[key] = value
    return result


def _no_constants(name: str) -> None:
    raise FileProblem(f"The value {name} is not allowed. Use an ordinary number.")


def parse_json(text: str) -> Any:
    """Read JSON text. Raise FileProblem with a plain explanation if it is broken."""
    try:
        return json.loads(
            text, object_pairs_hook=_no_duplicates, parse_constant=_no_constants
        )
    except json.JSONDecodeError as error:
        if not text.strip():
            raise FileProblem("The file is empty.") from None
        hint = next(
            (words for start, words in _JSON_HINTS if error.msg.startswith(start)),
            "Check the punctuation near this point.",
        )
        lines = text.splitlines() or [""]
        shown = lines[min(error.lineno, len(lines)) - 1].strip()
        if len(shown) > 90:
            shown = shown[:87] + "..."
        raise FileProblem(
            f"The file is not valid JSON. Look at line {error.lineno}, "
            f"character {error.colno}: {hint} The line reads: {shown}"
        ) from None
    except RecursionError:
        raise FileProblem("The file has too many brackets inside brackets.") from None


def read_json(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise FileProblem("The file is missing.") from None
    except UnicodeDecodeError:
        raise FileProblem(
            "The file is not saved as UTF-8 text. Open it in a text editor and "
            "save it again with the encoding set to UTF-8."
        ) from None
    return parse_json(text)


# --------------------------------------------------------------------------
# Settings (config.yaml)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Config:
    site_name: str
    tagline: str
    base_url: str
    contact_email: str
    tagline_tr: str = ""
    report_url: str = ""
    off_limits: str = ""

    @property
    def off_limits_words(self) -> tuple[str, ...]:
        """The words that no article may contain, such as the name of a country that the site leaves out."""
        return tuple(word.strip() for word in self.off_limits.split(",") if word.strip())

    @property
    def base_path(self) -> str:
        """The part of the address after the domain, such as /repository-name."""
        return urlsplit(self.base_url).path.rstrip("/")


def load_config(root: Path = ROOT) -> Config:
    path = root / "config.yaml"
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise FileProblem("config.yaml is missing.") from None
    except (yaml.YAMLError, UnicodeDecodeError):
        raise FileProblem(
            "config.yaml cannot be read. Check that every value is inside "
            "quotation marks and that each setting is on its own line."
        ) from None
    if not isinstance(raw, dict):
        raise FileProblem("config.yaml is empty or damaged.")

    values = {}
    optional = ("tagline_tr", "contact_email", "report_url", "off_limits")
    for name in ("site_name", "tagline", "base_url", *optional):
        value = raw.get(name) or ""
        if not isinstance(value, str) or not value.strip() and name not in optional:
            raise FileProblem(f'config.yaml needs a value for "{name}".')
        values[name] = value.strip()

    values["base_url"] = values["base_url"].rstrip("/")
    parts = urlsplit(values["base_url"])
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FileProblem(
            "The base_url in config.yaml must be a full web address, such as "
            "https://username.github.io/repository-name"
        )
    if parts.query or parts.fragment or re.search(r"[\s\"'<>\\]", values["base_url"]):
        raise FileProblem(
            "The base_url in config.yaml has characters that do not belong in it."
        )
    # The contact email may stay empty. The site then shows no address.
    if values["contact_email"] and not re.fullmatch(r"[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+", values["contact_email"]):
        raise FileProblem("The contact_email in config.yaml is not an email address.")
    # So may the page where readers report an error.
    if values["report_url"] and not re.fullmatch(r"https://[^\s\"'<>\\]+\.[^\s\"'<>\\]+", values["report_url"]):
        raise FileProblem("The report_url in config.yaml must be a full web address that starts with https://")
    return Config(**values)


# --------------------------------------------------------------------------
# Issues
# --------------------------------------------------------------------------

TURKISH_END = ".tr.json"  # the Turkish words of 2027-01-05.json are in 2027-01-05.tr.json


def issue_files(root: Path = ROOT, *, samples: bool = False, end: str = ".json") -> list[Path]:
    """Every issue file, oldest first. Sample issues are kept fully separate."""
    folder = root / "content" / "samples" if samples else root / "content"
    if not folder.is_dir():
        return []
    return sorted(
        path for path in folder.iterdir()
        if path.is_file() and path.name.endswith(end) and DATE_NAME.fullmatch(path.name.removesuffix(end))
    )


def dict_items(value: Any) -> Iterator[tuple[int, dict]]:
    """Number the groups in a list, skipping anything that is not a group."""
    if isinstance(value, list):
        for number, item in enumerate(value, start=1):
            if isinstance(item, dict):
                yield number, item


def cited_blocks(issue: dict) -> Iterator[tuple[str, dict]]:
    """Every part of an issue that can cite sources, with its plain-English name."""
    for number, item in dict_items(issue.get("news_facts")):
        yield f"News fact {number}", item
    for number, item in dict_items(issue.get("analysis")):
        yield f"Analysis paragraph {number}", item
    if isinstance(issue.get("data_table"), dict):
        yield "The data table", issue["data_table"]
    if isinstance(issue.get("counterargument"), dict):
        yield "The counterargument", issue["counterargument"]
    for number, response in dict_items(issue.get("responses")):
        for inner, item in dict_items(response.get("paragraphs")):
            yield f"Response {number}, paragraph {inner}", item
    for number, item in dict_items(issue.get("global_brief")):
        yield f"Global brief item {number}", item


def source_ids(block: dict) -> list[str]:
    ids = block.get("source_ids")
    return [item for item in ids if isinstance(item, str)] if isinstance(ids, list) else []


def count_words(*texts: Any) -> int:
    return sum(len(text.split()) for text in texts if isinstance(text, str))
