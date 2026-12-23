"""Everything that happens on GitHub: the two workflows, the settings check, and the copy for the reviewer."""

from __future__ import annotations

import re

import pytest
import yaml

import validate
from conftest import HOSTILE, ROOT, brief_issue, errors, full_issue, with_text_added
from reading_copy import reading_copy

FOLDER = ROOT / ".github/workflows"
TEXTS = {file.name: file.read_text(encoding="utf-8") for file in FOLDER.iterdir()}
WORKFLOWS = {name: yaml.load(text, Loader=yaml.BaseLoader) for name, text in TEXTS.items()}  # keeps "on" a plain word
CHECK, PUBLISH = WORKFLOWS["validate.yml"], WORKFLOWS["deploy.yml"]


def steps(workflow: dict) -> list[dict]:
    return [step for job in workflow["jobs"].values() for step in job["steps"]]


def commands(job: dict) -> list[str]:
    return [step.get("run") or step["uses"] for step in job["steps"]]


# --- The workflows -----------------------------------------------------------------

def test_there_are_only_these_two_workflows():
    assert set(WORKFLOWS) == {"validate.yml", "deploy.yml"}


def test_a_pull_request_is_checked_and_only_the_main_branch_is_published():
    assert CHECK["on"] == "pull_request"  # never "pull_request_target", which would give strangers more rights
    assert PUBLISH["on"] == {"push": {"branches": ["main"]}, "workflow_dispatch": ""}
    assert PUBLISH["jobs"]["build"]["if"] == "github.ref == 'refs/heads/main'"


def test_github_gives_only_the_permissions_that_are_needed():
    for workflow in WORKFLOWS.values():
        assert workflow["permissions"] == {"contents": "read"}
    extra = {name: job["permissions"] for workflow in WORKFLOWS.values() for name, job in workflow["jobs"].items() if "permissions" in job}
    assert extra == {"deploy": {"pages": "write", "id-token": "write"},
                     "publish": {"contents": "write", "pull-requests": "read", "actions": "write"}}
    assert not any("secrets." in text or "write-all" in text for text in TEXTS.values())


def test_only_tools_made_by_github_are_used():
    for step in [*steps(CHECK), *steps(PUBLISH)]:
        assert step.get("uses", "actions/").startswith("actions/")
        if step.get("uses", "").startswith("actions/checkout@"):
            assert step["with"] == {"fetch-depth": "0", "persist-credentials": "false"}


def test_nothing_from_a_pull_request_becomes_part_of_a_command():
    assert not [step["run"] for step in [*steps(CHECK), *steps(PUBLISH)] if "${{" in step.get("run", "")]


def test_a_problem_stops_everything_that_follows():
    """Rules first, then the tests, then the site. The site goes online only when all of them passed."""
    order = ["scripts/validate.py", "pytest", "scripts/build.py"]
    for job in (CHECK["jobs"]["check"], PUBLISH["jobs"]["build"]):
        found = [next(part for part in order if part in command) for command in commands(job) if any(part in command for part in order)]
        assert found == order
    assert PUBLISH["jobs"]["deploy"]["needs"] == "build"
    assert "deploy-pages" not in TEXTS["validate.yml"] and "upload-pages" not in TEXTS["validate.yml"]
    assert "continue-on-error" not in "".join(TEXTS.values()) and "always()" not in "".join(TEXTS.values())
    assert PUBLISH["jobs"]["build"]["steps"][-1]["with"] == {"path": "_site"}


def test_published_forecasts_are_compared_with_the_right_version():
    assert "python scripts/validate.py --base HEAD^1" in TEXTS["validate.yml"]
    step = next(step for step in steps(PUBLISH) if "validate.py" in step.get("run", ""))
    assert step["run"] == 'python scripts/validate.py --skip-links --base "$BEFORE"'
    assert step["env"] == {"BEFORE": "${{ github.event.before }}"}


# --- The settings check --------------------------------------------------------------

def set_up(project, base_url="https://someone.github.io/some-repo", contact_email="desk@velmora.example"):
    (project.root / "config.yaml").write_text(
        f'site_name: "ObjectiveReport"\ntagline: "A line"\nbase_url: "{base_url}"\ncontact_email: "{contact_email}"\n', encoding="utf-8")


@pytest.mark.parametrize("repository, base_url", [
    ("someone/some-repo", "https://someone.github.io/some-repo"),
    ("Someone/Some-Repo", "https://someone.github.io/Some-Repo"),
    ("Someone/some-repo", "https://Someone.github.io/some-repo/"),
    ("someone/someone.github.io", "https://someone.github.io"),
    ("someone/some-repo", "https://www.velmora.example"),
])
def test_right_settings_pass(project, repository, base_url):
    set_up(project, base_url)
    assert errors(project.check(repository=repository)) == ""


@pytest.mark.parametrize("base_url", [
    "https://username.github.io/repository-name", "https://someone.github.io", "https://someone.github.io/Some-Repo",
    "https://someone-else.github.io/some-repo", "http://someone.github.io/some-repo",
])
def test_a_wrong_address_is_refused_with_the_line_to_paste(project, base_url):
    set_up(project, base_url)
    text = errors(project.check(repository="someone/some-repo"))
    assert base_url in text and 'Change the line to  base_url: "https://someone.github.io/some-repo"' in text


def test_the_example_email_is_refused(project):
    set_up(project, contact_email="contact@example.com")
    assert "contact_email is still the example" in errors(project.check(repository="someone/some-repo"))


@pytest.mark.parametrize("line", ['contact_email: ""', "contact_email:", ""])
def test_the_email_may_be_left_out(project, line):
    set_up(project)
    settings = project.root / "config.yaml"
    settings.write_text(settings.read_text(encoding="utf-8").replace('contact_email: "desk@velmora.example"', line), encoding="utf-8")
    assert errors(project.check(repository="someone/some-repo")) == ""


def test_something_else_than_an_email_is_refused(project):
    set_up(project, contact_email="write to us")
    assert "contact_email in config.yaml is not an email address" in errors(project.check())


def test_settings_may_be_unfinished_on_your_own_computer(project):
    set_up(project, "https://username.github.io/repository-name", "contact@example.com")
    assert errors(project.check()) == ""


# --- The copy for the reviewer ---------------------------------------------------------

def every_value(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from every_value(item)
    elif isinstance(value, list):
        for item in value:
            yield from every_value(item)
    elif value is not None:
        yield str(value)


@pytest.mark.parametrize("issue", [full_issue(), brief_issue()], ids=["full", "brief"])
def test_the_copy_leaves_nothing_out(issue):
    copy = reading_copy(issue).replace("\\", "").lower()
    assert [value for value in every_value(issue) if value.lower() not in copy] == []


def test_codes_in_an_issue_do_nothing_in_the_copy():
    issue = with_text_added(full_issue(), " " + HOSTILE + " ![x](https://velmora.example/x.png) [y](https://velmora.example) # `z`")
    copy = reading_copy(issue)
    alone = re.sub(r"\\.", "", copy)  # every character that is shown as written is taken out
    alone = re.sub(r"\[[^\[\]]*\]\(<https://news\.example/s\d>\)", "", alone)  # and so are the links that we make
    assert not re.search(r"[\[\]`<!#]", re.sub(r"(?m)^#+ ", "", alone))
    assert "\\<script\\>alert(1)\\</script\\>" in copy


@pytest.mark.parametrize("text, shown", [
    ("2026. That was the year.", "2026\\. That was the year."), ("- a", "\\- a"), ("+ a", "\\+ a"), ("= a", "\\= a"),
    ("# a", "\\# a"), ("> a", "\\> a"), ("| a", "\\| a"), ("6 - 2 = 4.5", "6 - 2 = 4.5"),
])
def test_the_first_word_does_not_change_the_layout(text, shown):
    assert f"### Key Judgment\n\n{shown}\n" in reading_copy({**full_issue(), "key_judgment": text})


def test_only_new_issues_are_copied_and_only_after_they_passed(project, monkeypatch, tmp_path):
    project.add(full_issue("2027-01-05"))
    project.publish()
    project.add({**full_issue("2027-01-07"), "headline": "Ostmere Buys Two Ferries"})
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    def summary_for(event: str) -> str:
        summary.write_text("", encoding="utf-8")
        monkeypatch.setenv("GITHUB_EVENT_NAME", event)
        validate.publish_to_github(*validate.run(project.root, links="none", today=validate.parse_date("2027-01-10")))
        return summary.read_text(encoding="utf-8")

    text = summary_for("pull_request")
    assert "The rules check passed" in text and "## Ostmere Buys Two Ferries" in text and "Velmora Opens a Second Canal" not in text
    assert "Ostmere Buys Two Ferries" not in summary_for("push")
    project.add({**full_issue("2027-01-07"), "headline": "Ostmere Buys Two Ferries", "confidence": "very high"})
    text = summary_for("pull_request")
    assert "Not ready to publish" in text and "Ostmere Buys Two Ferries" not in text
