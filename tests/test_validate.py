"""Every rule in the validator: does it catch the mistake, and does it explain it?"""

from __future__ import annotations

import copy
import json
import re

import pytest

import validate
from common import FileProblem, parse_json
from conftest import ROOT, TODAY, errors, full_issue, warnings


# --- Things that must pass --------------------------------------------------

def test_good_issues_pass(project, full, brief):
    project.add(full)
    project.add(brief)
    assert errors(project.check()) == ""


def test_empty_project_passes(project):
    report = project.check()
    assert report.errors == [] and report.warnings == []


def test_the_real_project_passes():
    report, _ = validate.run(ROOT, links="none", history=False)
    assert errors(report) == ""


def test_complete_sample_follows_the_length_limits():
    sample = json.loads((ROOT / "content/samples/2026-12-21.json").read_text(encoding="utf-8"))
    assert validate.length_reminders(sample) == []


def test_brief_needs_only_five_fields(project, brief):
    assert set(brief) == {"date", "type", "headline", "global_brief", "sources"}
    project.add(brief)
    assert errors(project.check()) == ""


def test_optional_fields_can_be_left_out(project, full):
    del full["secondary_topics"], full["data_table"]
    full["sources"] = [s for s in full["sources"]]
    project.add(full)
    assert errors(project.check()) == ""


# --- The format -------------------------------------------------------------

@pytest.mark.parametrize("field", [
    "date", "headline", "primary_topic", "lead_model", "confidence", "key_judgment",
    "global_brief", "news_facts", "analysis", "counterargument", "scenarios", "actions",
    "responses", "editor_note", "forecast", "sources",
])
def test_missing_field(project, full, field):
    del full[field]
    project.add(full, "2027-01-05")
    assert f'has no "{field}"' in errors(project.check())


def test_misspelled_field_gets_a_suggestion(project, full):
    full["keyjudgment"] = full.pop("key_judgment")
    project.add(full)
    text = errors(project.check())
    assert 'unknown field, "keyjudgment"' in text and 'Did you mean "key_judgment"?' in text


def test_full_only_field_in_a_brief(project, brief, full):
    brief["forecast"] = full["forecast"]
    project.add(brief)
    assert 'unknown field, "forecast"' in errors(project.check())


def test_unknown_type_is_explained_once(project, full):
    full["type"] = "long"
    project.add(full)
    report = project.check()
    assert len(report.errors) == 1 and 'must be "full", "brief", or "withdrawn"' in errors(report)


@pytest.mark.parametrize("count", [4, 6])
def test_brief_needs_exactly_five_items(project, brief, count):
    brief["global_brief"] = (brief["global_brief"] * 2)[:count]
    project.add(brief)
    assert f'"global_brief" has {count} entries but needs exactly 5' in errors(project.check())


def test_unknown_topic_and_confidence(project, full):
    full["primary_topic"], full["confidence"] = "Mars", "medium"
    project.add(full)
    text = errors(project.check())
    assert '"primary_topic" has a value that is not allowed: "Mars"' in text
    assert "low, moderate, or high" in text


def test_topic_is_both_primary_and_secondary(project, full):
    full["secondary_topics"] = [full["primary_topic"]]
    project.add(full)
    assert "both the primary topic and a secondary topic" in errors(project.check())


def test_no_more_than_two_secondary_topics(project, full):
    full["secondary_topics"] = ["NATO", "Russia", "China"]
    project.add(full)
    assert '"secondary_topics" has 3 entries but needs no more than 2' in errors(project.check())


@pytest.mark.parametrize("text", ["two\nlines", "tab\there", "ends with a break\n", "hidden \u202e turn",
                                  "half an emoji \ud83d", "not allowed in a news feed \uffff"])
def test_line_breaks_and_hidden_or_damaged_characters(project, full, text):
    full["editor_note"] = text
    project.write("content/2027-01-05.json", json.dumps(full))
    assert "line break or a hidden or damaged character" in errors(project.check())


def test_empty_text(project, full):
    full["headline"] = "   "
    project.add(full)
    assert '"headline" is empty' in errors(project.check())


# --- Dates and file names ---------------------------------------------------

def test_date_and_file_name_differ(project, full):
    project.add(full, "2027-01-04")
    assert "file name says 2027-01-04, but the date inside says 2027-01-05" in errors(project.check())


@pytest.mark.parametrize("value", ["2027-02-30", "2027-1-5", "January 5, 2027", "2027-01-05\n", 20270105])
def test_dates_that_are_not_dates(project, full, value):
    full["date"] = value
    project.add(full, "2027-01-05")
    assert '"date"' in errors(project.check())


def test_issue_from_the_future(project, full):
    full = json.loads(json.dumps(full).replace("2027-01-05", "2072-01-05"))
    full["forecast"]["deadline"] = "2072-06-30"
    project.add(full)
    assert "is in the future" in errors(project.check())


def test_tomorrow_is_allowed_because_time_zones_differ(project):
    project.add(full_issue("2027-01-11"))
    assert errors(project.check(today=TODAY)) == ""


@pytest.mark.parametrize("name", ["2027-1-5.json", "issue.json", "2027-01-05.json.txt", "2027-01-05.JSON"])
def test_file_that_would_be_ignored(project, full, name):
    project.write(f"content/{name}", full)
    assert "file name is not correct" in errors(project.check())


# --- Broken JSON ------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ('{"a": 1 "b": 2}', "comma or a closing bracket is missing"),
    ('{"a": 1,}', "extra comma"),
    ('{"a": [1, 2,]}', "extra comma"),
    ('{"a": "one\ntwo"}', "line break"),
    ('{"a": "one', "closing quotation mark is missing"),
    ('{"a" 1}', "colon is missing"),
    ('{"a": 1} extra', "extra text"),
    ('{"a": "C:\\d"}', "backslash"),
    ('{"a": 1, "a": 2}', '"a" appears twice'),
    ('{"a": NaN}', "NaN is not allowed"),
    ("", "empty"),
])
def test_broken_json_is_explained(text, expected):
    with pytest.raises(FileProblem) as problem:
        parse_json(text)
    assert expected in str(problem.value)


@pytest.mark.parametrize("file", ["content/2027-01-05.json", "data/corrections.json", "data/models.json"])
def test_a_file_with_nothing_but_null_is_not_ignored(project, file):
    project.write(file, "null")
    assert [finding.file for finding in project.check().errors] == [file]


def test_broken_json_names_the_line(project, full):
    text = json.dumps(full, indent=2).replace('"type": "full",', '"type": "full"')
    project.write("content/2027-01-05.json", text)
    report = project.check()
    assert len(report.errors) == 1
    assert "not valid JSON. Look at line 4" in errors(report)


# --- Sources ----------------------------------------------------------------

def test_source_cited_but_missing(project, full):
    full["analysis"][0]["source_ids"] = ["s3", "s9"]
    project.add(full)
    assert 'Analysis paragraph 1 cites source "s9", which is not in the source list' in errors(project.check())


def test_source_listed_but_never_used(project, full):
    full["sources"].append({**full["sources"][0], "id": "s7", "outlet": "Corvessa Wire"})
    project.add(full)
    assert 'Source "s7" ("Corvessa Wire") is listed but never used' in errors(project.check())


def test_two_sources_share_an_id(project, full):
    full["sources"].append(dict(full["sources"][0]))
    project.add(full)
    assert 'Two sources share the ID "s1"' in errors(project.check())


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "data:text/html,hi", "www.example.com", "https://bad address.com",
    "https://nodot", "https://user:secret@example.com/", 'https://example.com/"onmouseover="x', "https://example.com/\n",
])
def test_unsafe_or_incomplete_web_address(project, full, url):
    full["sources"][0]["url"] = url
    project.add(full)
    assert "must be a complete web address that starts with https://" in errors(project.check())


@pytest.mark.parametrize("value, good", [
    ("2026-12-31", True), ("2026-12", True), ("2026", True),
    ("2026-13", False), ("2026-02-30", False), ("Dec 2026", False), ("", False),
])
def test_source_dates_can_be_partial_but_never_invented(project, full, value, good):
    full["sources"][0]["date"] = value
    project.add(full)
    assert (errors(project.check()) == "") == good


# --- Facts and verification labels ------------------------------------------

def test_fact_without_a_source(project, full):
    full["analysis"][0]["source_ids"] = []
    project.add(full)
    assert "Analysis paragraph 1 is marked as fact but cites no source" in errors(project.check())


def test_fact_without_a_source_in_a_response(project, full):
    full["responses"][1]["paragraphs"][0]["kind"] = "fact"
    project.add(full)
    assert "Response 2, paragraph 1 is marked as fact but cites no source" in errors(project.check())


def test_confirmed_with_one_ordinary_source(project, full):
    full["news_facts"][0]["source_ids"] = ["s1"]
    project.add(full)
    text = errors(project.check())
    assert 'News fact 1 is marked CONFIRMED but cites only one source ("Velmora Courier")' in text


def test_confirmed_with_one_primary_document(project, full):
    full["news_facts"][0]["source_ids"] = ["s3"]
    project.add(full)
    assert errors(project.check()) == ""


def test_raw_data_is_not_a_primary_document(project, full):
    full["news_facts"][0]["source_ids"] = ["s4"]
    project.add(full)
    assert "News fact 1 is marked CONFIRMED but cites only one source" in errors(project.check())


def test_two_articles_from_one_outlet_count_as_one(project, full):
    full["sources"][1]["outlet"] = "velmora courier "
    project.add(full)
    assert "sources all come from" in errors(project.check())


def test_global_brief_follows_the_same_rule(project, brief):
    brief["global_brief"][0]["source_ids"] = ["s2"]
    project.add(brief)
    assert "Global brief item 1 is marked CONFIRMED but cites only one source" in errors(project.check())


def test_news_without_any_source(project, full):
    full["news_facts"][0]["source_ids"] = []
    project.add(full)
    assert "News fact 1 cites no source" in errors(project.check())


# --- Table and chart --------------------------------------------------------

def test_table_row_with_a_missing_cell(project, full):
    full["data_table"]["rows"][1].pop()
    project.add(full)
    assert "Row 2 of the data table has 2 cells, but there are 3 columns" in errors(project.check())


def test_chart_column_does_not_exist(project, full):
    full["data_table"]["chart"]["value_column"] = "Boats"
    project.add(full)
    assert "the table has no column with that name" in errors(project.check())


@pytest.mark.parametrize("value", ["1200", None, -5])
def test_chart_needs_ordinary_numbers(project, full, value):
    full["data_table"]["rows"][0][1] = value
    project.add(full)
    assert 'The chart cannot be drawn from the column "Ships"' in errors(project.check())


# --- Scenarios, models, and forecasts ---------------------------------------

def test_probabilities_must_total_100(project, full):
    full["scenarios"][0]["probability"] = 55
    project.add(full)
    assert "add up to 95, not 100 (55 + 40)" in errors(project.check())


@pytest.mark.parametrize("value", [0.6, "60", "60%", 0, 100, -5, None, True])
def test_probability_must_be_a_whole_percentage(project, full, value):
    full["forecast"]["probability"] = value
    project.add(full)
    assert "Write a whole number from 1 to 99" in errors(project.check())


@pytest.mark.parametrize("name", ["Model F", "model a", "Dr. Smith"])
def test_unknown_author(project, full, name):
    full["lead_model"] = name
    project.add(full)
    text = errors(project.check())
    assert "is not one of our models" in text and "Model A, Model B, Model C, Model D, or Model E" in text


def test_unknown_responder(project, full):
    full["responses"][0]["model"] = "Model Z"
    project.add(full)
    assert 'Response 1, "model" is "Model Z", which is not one of our models' in errors(project.check())


def test_lead_author_cannot_respond(project, full):
    full["responses"][0]["model"] = "Model A"
    project.add(full)
    assert "Model A is the lead author and also wrote a response" in errors(project.check())


def test_two_responses_by_the_same_model(project, full):
    full["responses"][0]["model"] = "Model D"
    project.add(full)
    assert "Both responses are by Model D" in errors(project.check())


@pytest.mark.parametrize("field", ["deadline", "probability"])
def test_forecast_without_a_deadline_or_probability(project, full, field):
    del full["forecast"][field]
    project.add(full)
    assert f'The forecast has no "{field}"' in errors(project.check())


def test_deadline_before_the_issue(project, full):
    full["forecast"]["deadline"] = "2027-01-05"
    project.add(full)
    assert "is not after the issue date" in errors(project.check())


def test_forecast_id_already_in_use(project):
    second = full_issue("2027-01-07")
    second["forecast"]["id"] = "F-2027-01-05"
    project.add(full_issue("2027-01-05"))
    project.add(second)
    report = project.check()
    assert "F-2027-01-05 is already in use by the issue of 2027-01-05" in errors(report)
    assert report.errors[0].file == "content/2027-01-07.json"


# --- Samples ----------------------------------------------------------------

def test_sample_cannot_be_published(project, full):
    project.add({"sample": True, **full})
    assert "sample issue, so it can never be published" in errors(project.check())


def test_sample_folder_needs_the_sample_mark(project, full):
    project.write("content/samples/2027-01-05.json", full)
    assert "not marked as a sample" in errors(project.check())


# --- Outcomes and corrections -----------------------------------------------

def _outcome(**changes):
    return {"forecast_id": "F-2027-01-05", "outcome": "correct", "date_resolved": "2027-01-09",
            "explanation": "It happened.", "source_url": "https://news.example/result", **changes}


def test_good_outcome(project, full):
    project.add(full)
    project.write("data/forecast_outcomes.json", [_outcome()])
    assert errors(project.check()) == ""


@pytest.mark.parametrize("change, expected", [
    ({"forecast_id": "F-1999-01-01"}, "no forecast with the ID F-1999-01-01"),
    ({"outcome": "wrong"}, "correct, incorrect, or unresolved"),
    ({"date_resolved": "2027-01-01"}, "before the forecast was made"),
    ({"date_resolved": "2028-01-01"}, "in the future"),
    ({"explanation": ""}, "is empty"),
])
def test_bad_outcome(project, full, change, expected):
    project.add(full)
    project.write("data/forecast_outcomes.json", [_outcome(**change)])
    assert expected in errors(project.check())


def test_outcome_needs_a_link_unless_unresolved(project, full):
    entry = _outcome()
    del entry["source_url"]
    project.add(full)
    project.write("data/forecast_outcomes.json", [entry])
    assert 'has no "source_url"' in errors(project.check())
    project.write("data/forecast_outcomes.json", [{**entry, "outcome": "unresolved"}])
    assert errors(project.check()) == ""


def test_two_outcomes_for_one_forecast(project, full):
    project.add(full)
    project.write("data/forecast_outcomes.json", [_outcome(), _outcome(outcome="incorrect")])
    assert "has two outcomes" in errors(project.check())


def test_reminder_when_a_forecast_is_due(project, full):
    from datetime import date
    project.add(full)
    notes = " ".join(project.check(today=date(2027, 7, 1)).notes)
    assert "F-2027-01-05 was due on 2027-06-30" in notes


def test_correction_must_point_to_an_issue(project, full):
    entry = {"date": "2027-01-08", "issue": "2027-01-05", "what_was_wrong": "A date.", "what_changed": "The date."}
    project.add(full)
    project.write("data/corrections.json", [entry])
    assert errors(project.check()) == ""
    project.write("data/corrections.json", [{**entry, "issue": "2026-12-31"}])
    assert "there is no such issue" in errors(project.check())


def test_only_the_lead_analysis_can_have_subheadings(project, full):
    full["responses"][0]["paragraphs"][0]["heading"] = "Not here"
    full["analysis"][1]["heading"] = ""
    project.add(full)
    text = errors(project.check())
    assert 'unknown field, "heading"' in text and 'Analysis paragraph 2, "heading"' in text


# --- Warnings ---------------------------------------------------------------

def test_length_and_style_are_warnings_only(project, full):
    full["analysis"][1]["text"] = "This has <b>codes</b> and a quote: \"" + "word " * 15 + "\" in it."
    full["analysis"][1]["heading"] = "A subheading that goes on and on until nobody wants to read it"
    full["editor_note"] = "word " * 101
    project.add(full)
    report = project.check()
    assert report.errors == []
    text = warnings(report)
    for expected in ("The target is 1,200-1,600", "has 1 subheading. The target is 3 to 5", "Under 60 reads better",
                     "The target is 200-250", "The maximum is 100",
                     "HTML or Markdown codes", "A direct quote has 15 words"):
        assert expected in text


# --- Messages ---------------------------------------------------------------

TECHNICAL = re.compile(r"\b(schema|regex|pattern|instance|property|properties|NoneType|traceback|dict|str|enum|validator)\b", re.I)
ODD_VALUES = [None, True, -1, 0.5, "", "x", "\n", [], {}, [[]], [None], {"x": 1}]


def _spots(value, path=()):
    """Every position inside an issue."""
    yield path
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for key, item in items:
        yield from _spots(item, path + (key,))


def _replaced(issue, path, value):
    issue = copy.deepcopy(issue)
    if not path:
        return value
    target = issue
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return issue


@pytest.mark.parametrize("odd", ODD_VALUES, ids=repr)
def test_any_wrong_value_gets_a_plain_answer_and_never_a_crash(odd):
    """Put a wrong value in every position of an issue, one at a time."""
    issue = full_issue()
    del issue["responses"][1]["paragraphs"][0]["source_ids"][:]
    for path in _spots(issue):
        report = validate.Report()
        validate.check_issue(_replaced(issue, path, copy.deepcopy(odd)), "2027-01-05", "file.json", report, today=TODAY)
        for finding in report.errors:
            assert not TECHNICAL.search(str(finding)), (path, str(finding))
            assert finding.message[0].isupper() or finding.message[0] == '"', str(finding)


def test_github_messages_cannot_be_forged(project, full, monkeypatch, tmp_path, capsys):
    """Text from an issue must not be able to give commands to GitHub."""
    full["headline"] = "x\n::set-output name=a::b"
    full["lead_model"] = "Model %0A::error::forged | <script>"
    project.add(full)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    report = project.check()
    print(validate.as_text(report))
    validate.publish_to_github(report, validate.Content())
    commands = [line for line in capsys.readouterr().out.splitlines() if line.strip().startswith("::")]
    assert len(commands) == len(report.errors) + len(report.warnings)
    assert all(line.startswith(("::error file=content/", "::warning file=content/")) for line in commands)
    assert "Model %250A::error::forged" in "".join(commands)  # shown as written, not as a new line
    summary = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "Not ready to publish" in summary and "<script>" not in summary


# --- The guide stays accurate -----------------------------------------------

def test_schema_guide_mentions_every_field():
    guide = (ROOT / "SCHEMA.md").read_text(encoding="utf-8")
    schema = json.loads((ROOT / "scripts/schema.json").read_text(encoding="utf-8"))
    names, values = set(), set()

    def walk(node, key=""):
        if isinstance(node, dict):
            if key not in ("models", "topics"):
                names.update(node.get("properties", {}))
                values.update(v for v in node.get("enum", []) if isinstance(v, str))
                for inner, item in node.items():
                    walk(item, inner)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(schema["$defs"])
    assert {name for name in names if f"`{name}`" not in guide and f'"{name}"' not in guide} == set()
    assert {value for value in values if f'"{value}"' not in guide} == set()
