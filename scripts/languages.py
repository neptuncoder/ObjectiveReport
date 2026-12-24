"""The two languages of the site: English, the main one, and Turkish.

The page templates and the programs are written in English. data/tr.json holds the
Turkish words for each of their texts.

An issue is written in English too. Its Turkish words are in a second file next to
it, such as content/2027-01-05.tr.json. That file holds words only. The sources, the
labels, the dates, and the probabilities always come from the English file, so the
two versions of an article can never disagree about them.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Iterator, Mapping

from common import ROOT, FileProblem, read_json

WORDS_FILE = "data/tr.json"


# --------------------------------------------------------------------------
# The languages
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Language:
    code: str                # used in the names of files
    tag: str                 # for browsers, screen readers, and news readers
    share_tag: str           # for social networks
    name: str                # as its own speakers write it
    folder: str              # stands in front of the address of every page
    months: tuple[str, ...]
    words_per_minute: int    # average reading speed of adults
    words: Mapping[str, str] = field(default_factory=dict, compare=False, repr=False)

    def say(self, text: str) -> str:
        """The words for one English text of the site. Without a translation, it stays English."""
        return self.words.get(text, text)

    def long_date(self, value: date | str) -> str:
        """January 5, 2027 or 5 Ocak 2027. Partial source dates stay partial."""
        year, *rest = (value.isoformat() if isinstance(value, date) else value).split("-")
        if not rest:
            return year
        month = self.months[int(rest[0]) - 1]
        if len(rest) == 1:
            return f"{month} {year}"
        return f"{int(rest[1])} {month} {year}" if self.code == "tr" else f"{month} {int(rest[1])}, {year}"

    def percent(self, number: float) -> str:
        return f"%{number}" if self.code == "tr" else f"{number}%"

    def number(self, value: float) -> str:
        """1,450.5 or 1.450,5."""
        text = f"{value:,}"
        return text.translate(str.maketrans(",.", ".,")) if self.code == "tr" else text

    # The templates call these two. Jinja writes %(name)s for a value and %% for a percent sign.
    # The dictionary uses {name} and an ordinary percent sign, which are easier to read.

    def gettext(self, message: str) -> str:
        if not self.words:
            return message
        return re.sub(r"\{(\w+)\}", r"%(\1)s", self.say(plain_message(message)).replace("%", "%%"))

    def ngettext(self, one: str, many: str, number: int) -> str:
        """English needs a second form for more than one. Turkish uses the same words for both."""
        return self.gettext(one if self.words or number == 1 else many)


ENGLISH = Language(
    "en", "en-US", "en_US", "English", "",
    ("January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"), 238)
TURKISH = Language(
    "tr", "tr", "tr_TR", "T\u00fcrk\u00e7e", "tr/",
    ("Ocak", "\u015eubat", "Mart", "Nisan", "May\u0131s", "Haziran", "Temmuz",
     "A\u011fustos", "Eyl\u00fcl", "Ekim", "Kas\u0131m", "Aral\u0131k"), 166)


def plain_message(message: str) -> str:
    """A text of a template the way the dictionary writes it."""
    return re.sub(r"%\((\w+)\)s", r"{\1}", message).replace("%%", "%")


def load_words(root: Path = ROOT) -> dict[str, str]:
    """Read data/tr.json. It is divided into groups, one for each page, so that people find their way."""
    groups = read_json(root / WORDS_FILE)
    words: dict[str, str] = {}
    for name, group in groups.items() if isinstance(groups, dict) else [("The file", None)]:
        if not isinstance(group, dict) or not all(isinstance(text, str) and text.strip() for text in group.values()):
            raise FileProblem(f'{WORDS_FILE}: "{name}" must be a group of English texts, each with its Turkish text.')
        for english, turkish in group.items():
            if english in words:
                raise FileProblem(f'{WORDS_FILE}: The text "{english[:60]}" appears in two groups. Delete one of them.')
            words[english] = turkish
    return words


# --------------------------------------------------------------------------
# The words of an issue
# --------------------------------------------------------------------------

class EnglishText(str):
    """A text that is still in English on a Turkish page. The page tells browsers and screen readers."""


def words_of(issue: dict) -> dict:
    """Only the words of an issue, in the format of a Turkish file."""
    def parts(item: dict, *names: str) -> dict:
        return {name: item[name] for name in names if name in item}

    def texts(items: list[dict]) -> list[str]:
        return [item["text"] for item in items]

    if issue["type"] == "withdrawn":
        words = parts(issue, "date", "reason")
        if "statement" in issue.get("forecast", {}):
            words["forecast"] = issue["forecast"]["statement"]
        return words

    words = {**parts(issue, "date", "headline"), "global_brief": texts(issue["global_brief"])}
    if issue["type"] != "full":
        return words
    words.update(
        key_judgment=issue["key_judgment"],
        news_facts=texts(issue["news_facts"]),
        analysis=[parts(item, "heading", "text") for item in issue["analysis"]],
        counterargument=issue["counterargument"]["text"],
        scenarios=[parts(item, "title", "description", "indicators") for item in issue["scenarios"]],
        actions=[parts(item, "actor", "action") for item in issue["actions"]],
        responses=[{**parts(item, "challenged_claim"), "paragraphs": texts(item["paragraphs"])}
                   for item in issue["responses"]],
        editor_note=issue["editor_note"],
        forecast=issue["forecast"]["statement"],
    )
    if "data_table" in issue:
        words["data_table"] = parts(issue["data_table"], "title", "columns", "rows", "calculation")
    return words


def with_words(issue: dict, words: dict) -> dict:
    """The same issue in other words. Everything that is not a word stays as it is."""
    def put(items: list[dict], texts: list[str]) -> None:
        for item, text in zip(items, texts):
            item["text"] = text

    issue = copy.deepcopy(issue)
    if issue["type"] == "withdrawn":
        issue["reason"] = words["reason"]
        if "forecast" in words:
            issue["forecast"]["statement"] = words["forecast"]
        return issue

    issue["headline"] = words["headline"]
    put(issue["global_brief"], words["global_brief"])
    if issue["type"] != "full":
        return issue

    issue.update({name: words[name] for name in ("key_judgment", "actions", "editor_note")})
    put(issue["news_facts"], words["news_facts"])
    for name in ("analysis", "scenarios"):
        for item, other in zip(issue[name], words[name]):
            item.update(other)
    if "data_table" in issue:
        table, other = issue["data_table"], words["data_table"]
        if "chart" in table:  # the chart calls its columns by their names
            table["chart"] = {use: other["columns"][table["columns"].index(name)] for use, name in table["chart"].items()}
        table.update(other)
    issue["counterargument"]["text"] = words["counterargument"]
    for item, other in zip(issue["responses"], words["responses"]):
        item["challenged_claim"] = other["challenged_claim"]
        put(item["paragraphs"], other["paragraphs"])
    issue["forecast"]["statement"] = words["forecast"]
    return issue


def marked_as_english(value: Any) -> Any:
    """The same words, each one marked as English."""
    if isinstance(value, dict):
        return {name: marked_as_english(item) for name, item in value.items()}
    if isinstance(value, list):
        return [marked_as_english(item) for item in value]
    return EnglishText(value) if isinstance(value, str) else value


def in_turkish(issue: dict, words: dict | None) -> dict:
    """The issue for the Turkish pages. Without a Turkish file, its texts stay English and say so."""
    return with_words(issue, words or marked_as_english(words_of(issue)))


# --------------------------------------------------------------------------
# Comparing the two versions
# --------------------------------------------------------------------------

def text_pairs(english: Any, turkish: Any, path: tuple = ()) -> Iterator[tuple[tuple, str, str]]:
    """Every English text with its Turkish text and its place. Only for two versions with the same parts."""
    if isinstance(english, dict):
        for name, item in english.items():
            if name != "date":
                yield from text_pairs(item, turkish[name], (*path, name))
    elif isinstance(english, list):
        for number, item in enumerate(english):
            yield from text_pairs(item, turkish[number], (*path, number))
    elif isinstance(english, str):
        yield path, english, turkish


def numbers_in(text: str, language: Language) -> dict[float, str]:
    """The numbers in a text, whatever they look like: 1,200.5 in English is 1.200,5 in Turkish."""
    group, point = (".", ",") if language.code == "tr" else (",", ".")
    found = re.findall(rf"[0-9]+(?:\{group}[0-9]{{3}}(?![0-9]))*(?:\{point}[0-9]+)?", text)
    return {float(number.replace(group, "").replace(point, ".")): number for number in found}
