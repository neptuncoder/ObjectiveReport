"""A readable copy of an issue, for anyone who looks at it on GitHub.

An issue file is hard to read because it is full of codes. When a pull request
is checked, this copy appears on the summary page of the check. It is made from
the same file that would go live, so it shows everything in it.
"""

from __future__ import annotations

import re
from typing import Any

from common import source_ids


def as_written(text: Any) -> str:
    """Show every character exactly as it is written. Nothing can turn into a link, a picture, or a heading."""
    text = re.sub(r"([\\`*_{}\[\]<>|#~@!&$])", r"\\\1", str(text))
    text = re.sub(r"^(\d+)([.)])", r"\1\\\2", text)  # not the start of a numbered list
    return re.sub(r"^([-+=])", r"\\\1", text)        # not the start of a bullet list or a line


def _link(words: str, url: str) -> str:
    for character, code in (("\\", "%5C"), ("<", "%3C"), (">", "%3E")):
        url = url.replace(character, code)
    return f"[{as_written(words)}](<{url}>)"


class _Copy:
    """Collects the lines of one copy."""

    def __init__(self, issue: dict):
        self.issue = issue
        self.addresses = {source["id"]: source["url"] for source in issue["sources"]}
        self.lines: list[str] = []

    def heading(self, words: str) -> None:
        self.lines += [f"### {words}", ""]

    def paragraph(self, *parts: str) -> None:
        self.lines += ["".join(parts), ""]

    def bullets(self, items) -> None:
        self.lines += [*(f"- {item}" for item in items), ""]

    def cites(self, block: dict) -> str:
        """The source codes of a block, each one a link to the source itself."""
        links = [_link(source_id, self.addresses[source_id]) for source_id in source_ids(block)]
        return f" ({', '.join(links)})" if links else ""

    def news(self, items: list[dict]) -> None:
        self.bullets(f"**{item['verification']}:** {as_written(item['text'])}{self.cites(item)}" for item in items)

    def argument(self, paragraphs: list[dict]) -> None:
        for item in paragraphs:
            if "heading" in item:
                self.lines += [f"#### {as_written(item['heading'])}", ""]
            self.paragraph(f"**{item['kind'].capitalize()}:** ", as_written(item["text"]), self.cites(item))

    def table(self, table: dict) -> None:
        def row(cells) -> str:
            return "| " + " | ".join("n/a" if cell is None else as_written(cell) for cell in cells) + " |"

        self.paragraph(f"**{as_written(table['title'])}**")
        self.lines += [row(table["columns"]), "|" + " --- |" * len(table["columns"]), *map(row, table["rows"]), ""]
        if "chart" in table:
            self.paragraph(f"Bar chart: {as_written(table['chart']['value_column'])}, by {as_written(table['chart']['label_column'])}")
        if "calculation" in table:
            self.paragraph("Our calculation: ", as_written(table["calculation"]))
        self.paragraph("Raw data:", self.cites(table))


def _notice(issue: dict) -> str:
    """An article that was taken down. Only the reason and the forecast are left."""
    lines = [f"## The article of {issue['date']} is withdrawn", "",
             f"- **Withdrawn on:** {issue['withdrawn_on']}", f"- **Reason:** {as_written(issue['reason'])}"]
    if "forecast" in issue:
        forecast = issue["forecast"]
        statement = as_written(forecast["statement"]) if "statement" in forecast else "The statement was taken down too."
        lines.append(f"- **Its forecast stays in the record:** {forecast['probability']}% by {forecast['deadline']}. {statement}")
    return "\n".join(lines) + "\n"


def reading_copy(issue: dict) -> str:
    """The whole issue, in the same order as on the website. Only for an issue that passed the check."""
    if issue["type"] == "withdrawn":
        return _notice(issue)
    copy, full = _Copy(issue), issue["type"] == "full"
    topics = [issue["primary_topic"]] if "primary_topic" in issue else []
    topics += issue.get("secondary_topics", [])

    copy.lines += [f"## {as_written(issue['headline'])}", ""]
    copy.bullets([
        f"**Date:** {issue['date']}",
        f"**Type:** {issue['type']}",
        *([f"**Topics:** {', '.join(topics)}"] if topics else []),
        *([f"**Author:** {issue['lead_model']}", f"**Confidence:** {issue['confidence']}"] if full else []),
    ])
    if full:
        copy.heading("Key Judgment")
        copy.paragraph(as_written(issue["key_judgment"]))
        copy.heading("The News")
        copy.news(issue["news_facts"])
        copy.heading("Analysis")
        copy.argument(issue["analysis"])
        if "data_table" in issue:
            copy.heading("The Data")
            copy.table(issue["data_table"])
        copy.heading("Strongest Counterargument")
        copy.paragraph(as_written(issue["counterargument"]["text"]), copy.cites(issue["counterargument"]))
        copy.heading("Scenarios")
        for scenario in issue["scenarios"]:
            copy.paragraph(f"**{scenario['probability']}%: {as_written(scenario['title'])}.** ", as_written(scenario["description"]))
            copy.bullets(f"Early warning sign: {as_written(sign)}" for sign in scenario["indicators"])
        copy.heading("Recommended Actions")
        copy.bullets(f"**{as_written(item['actor'])}:** {as_written(item['action'])}" for item in issue["actions"])
        for response in issue["responses"]:
            copy.heading(f"Response from {response['model']}")
            copy.paragraph("**Disputes this claim:** ", as_written(response["challenged_claim"]))
            copy.argument(response["paragraphs"])
        copy.heading("Editor's Note")
        copy.paragraph(as_written(issue["editor_note"]))
        forecast = issue["forecast"]
        copy.heading("Forecast")
        copy.paragraph(f"**{forecast['probability']}% by {forecast['deadline']}:** ", as_written(forecast["statement"]))
        copy.paragraph(f"The ID is {as_written(forecast['id'])}. After the merge, this forecast can never be changed or removed.")
    copy.heading("Global Brief")
    copy.news(issue["global_brief"])
    copy.heading("Sources")
    copy.bullets(
        f"**{as_written(source['id'])}:** {as_written(source['outlet'])}, {_link(source['title'], source['url'])}, "
        f"{source['date']}, {source['access']} access, {source['type']}"
        for source in issue["sources"])
    return "\n".join(copy.lines).rstrip() + "\n"
