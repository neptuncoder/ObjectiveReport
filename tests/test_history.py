"""Published forecasts are permanent. These tests use a real, temporary Git history."""

from __future__ import annotations

import pytest

from conftest import errors, full_issue, warnings

OUTCOME = {"forecast_id": "F-2027-01-05", "outcome": "incorrect", "date_resolved": "2027-01-09",
           "explanation": "It did not happen.", "source_url": "https://news.example/result"}


@pytest.fixture
def published(project, full):
    project.add(full)
    project.write("data/forecast_outcomes.json", [OUTCOME])
    project.publish()
    return project


def check(project, **options):
    return project.check(history=True, **options)


def test_nothing_changed(published):
    assert errors(check(published)) == ""


def test_adding_a_new_issue_is_fine(published):
    published.add(full_issue("2027-01-07"))
    assert errors(check(published)) == ""


@pytest.mark.parametrize("field, value, words", [
    ("probability", 90, 'probability of the published forecast F-2027-01-05 was changed from "60" to "90"'),
    ("deadline", "2027-12-31", "deadline of the published forecast"),
    ("statement", "The canal will open one day.", "statement of the published forecast"),
])
def test_altered_forecast(published, full, field, value, words):
    full["forecast"][field] = value
    published.add(full)
    assert words in errors(check(published))


def test_changing_the_author_also_alters_the_record(published, full):
    full["lead_model"] = "Model B"
    published.add(full)
    assert 'author of the published forecast F-2027-01-05 was changed from "Model A" to "Model B"' in errors(check(published))


def test_new_id_counts_as_removal(published, full):
    full["forecast"]["id"] = "F-NEW"
    published.add(full)
    assert "F-2027-01-05 was removed or given a new ID" in errors(check(published))


def test_deleted_issue(published):
    (published.root / "content/2027-01-05.json").unlink()
    assert "F-2027-01-05 was removed or given a new ID" in errors(check(published))


def test_turning_a_full_issue_into_a_brief(published, brief):
    published.add({**brief, "date": "2027-01-05"})
    assert "F-2027-01-05 was removed" in errors(check(published))


def test_moving_the_forecast_to_another_date(published, full):
    (published.root / "content/2027-01-05.json").unlink()
    published.add({**full, "date": "2027-01-06"})
    assert 'issue date of the published forecast F-2027-01-05 was changed' in errors(check(published))


def test_wrong_forecast_cannot_be_hidden(published):
    published.write("data/forecast_outcomes.json", [])
    assert "outcome of forecast F-2027-01-05 (incorrect) was removed" in errors(check(published))


def test_changed_outcome_is_pointed_out(published):
    published.write("data/forecast_outcomes.json", [{**OUTCOME, "outcome": "correct"}])
    report = check(published)
    assert errors(report) == "" and "changed from incorrect to correct" in warnings(report)


def test_edit_without_a_correction_is_pointed_out(published, full):
    full["key_judgment"] = "The canal will open late."
    published.add(full)
    report = check(published)
    assert errors(report) == "" and "no correction was logged" in warnings(report)
    published.write("data/corrections.json", [{
        "date": "2027-01-08", "issue": "2027-01-05", "what_was_wrong": "Too long.", "what_changed": "Shortened."}])
    assert "no correction was logged" not in warnings(check(published))


def test_broken_file_is_reported_once(published):
    published.write("content/2027-01-05.json", "{")
    text = errors(check(published))
    assert "not valid JSON" in text and "was removed" not in text


def test_pull_request_is_compared_with_the_version_it_names(published, full):
    """GitHub passes the published version by its commit number."""
    before = published.git("rev-parse", "HEAD")
    full["forecast"]["probability"] = 90
    published.add(full)
    after = published.publish()
    assert errors(check(published, base=after)) == ""
    assert "probability of the published forecast" in errors(check(published, base=before))


def test_unknown_version_stops_the_check(published):
    assert "could not be found, so published forecasts could not be protected" in errors(check(published, base="nonsense"))


def test_first_upload_has_nothing_to_compare(published):
    report = check(published, base="0" * 40)
    assert errors(report) == "" and any("first upload" in note for note in report.notes)


# --- A forecast that was changed although the check said no ---------------------------

def test_a_changed_forecast_can_be_put_back(published, full):
    published.add({**full, "forecast": {**full["forecast"], "probability": 90}})
    published.publish()
    published.add({**full, "forecast": {**full["forecast"], "probability": 70}})
    assert 'was changed from "90" to "70"' in errors(check(published))
    published.add(full)
    report = check(published)
    assert errors(report) == "" and "put back to the way it was first published" in warnings(report)


def test_a_new_id_can_be_put_back(published, full):
    published.add({**full, "forecast": {**full["forecast"], "id": "F-NEW"}})
    published.write("data/forecast_outcomes.json", [])
    published.publish()
    published.add(full)
    report = check(published)
    assert errors(report) == "" and "put back to the way it was first published" in warnings(report)


def test_drafts_inside_a_pull_request_do_not_count_as_published(published, full):
    """Only versions that reached the main branch are published. Work on the way there is not."""
    published.git("switch", "--quiet", "--create", "new-issue")
    draft = full_issue("2027-01-08")
    draft["forecast"]["probability"] = 20
    published.add(draft)
    published.publish()
    published.add(full_issue("2027-01-08"))
    published.publish()
    published.git("switch", "--quiet", "main")
    published.git("merge", "--quiet", "--no-ff", "--message", "Merge the new issue", "new-issue")
    assert errors(check(published)) == ""
    published.add(draft)
    assert 'was changed from "60" to "20"' in errors(check(published))
