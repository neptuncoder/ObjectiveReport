"""Building the site: the right pages, the right links, and never a sample on the live site."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

import pytest

import build
from conftest import BASE_URL, HOSTILE, ROOT, TODAY, brief_issue, every_kind_of_issue, full_issue
from languages import ENGLISH, TURKISH
from pages import Site

BASE = "/some-repo"


# --- Links ----------------------------------------------------------------------

def broken_links(site: Site) -> list[str]:
    """Follow every link inside the site, including links to a place on a page."""
    problems = []
    for page in site.pages():
        for element in page.all():
            address = element.attrs.get("href") or element.attrs.get("src") or ""
            if not address or address.startswith(("http://", "https://", "mailto:")):
                continue
            path, _, place = address.partition("#")
            path = path.split("?")[0]
            if path and not path.startswith(site.base_path + "/"):
                problems.append(f"{page.path}: {address} does not start with {site.base_path}/")
                continue
            target = path.removeprefix(site.base_path + "/")
            if path and not site.file(target).is_file():
                problems.append(f"{page.path}: {address} does not exist")
            elif place and (site.page(target) if path else page).by_id(place) is None:
                problems.append(f"{page.path}: nothing on the page is called #{place}")
    return problems


@pytest.mark.parametrize("name", ["samples", "live", "hostile", "empty"])
def test_every_link_inside_the_site_works(sites, name):
    assert broken_links(sites[name]) == []


def test_the_site_can_move_to_another_address(project, full):
    """With an address of its own, the site has no repository name in its links."""
    config = build.Config("ObjectiveReport", "One analysis each day", "https://www.example.org", "desk@example.com")
    project.add(full)
    project.build(config=config)
    site = Site(project.root / "_site", "https://www.example.org")
    assert broken_links(site) == []
    text = site.file("").read_text(encoding="utf-8")
    assert "some-repo" not in text and 'href="//' not in text
    assert 'href="/archive/"' in text and "https://www.example.org/" in text


def test_every_file_named_in_the_style_sheet_exists():
    folder = ROOT / "static/css"
    files = re.findall(r'url\("([^"]+)"\)', (folder / "site.css").read_text(encoding="utf-8"))
    assert files and all((folder / file).is_file() for file in files)


# --- Samples stay private -------------------------------------------------------

def test_samples_never_reach_the_live_site(project):
    shutil.copytree(ROOT / "content/samples", project.root / "content/samples", dirs_exist_ok=True)
    site = project.build()
    for file in site.folder.rglob("*"):
        if file.is_file() and file.suffix not in (".css", ".woff2", ".png"):
            text = str(file.relative_to(site.folder)) + file.read_text(encoding="utf-8")
            assert not re.search("sample|Velmora|Ostmere", text, re.IGNORECASE), f"A sample is mentioned in {file.name}"


def test_the_live_folder_refuses_samples(project):
    with pytest.raises(ValueError, match="never be part of the live site"):
        project.build("_site", include_samples=True)
    with pytest.raises(ValueError, match="only be built into"):
        project.build("somewhere-else")


def test_samples_are_clearly_marked_in_the_preview(sites):
    site = sites["samples"]
    sample = site.page("issues/sample-2026-12-21/")
    assert sample.one("title").text.startswith("SAMPLE:")
    assert sample.one("p", cls="sample-notice").text.startswith("SAMPLE. Everything on this page is fiction")
    assert "Local preview" in sample.one("div", cls="preview-strip").text
    for path in ("", "archive/", "topics/eastern-europe/", "models/model-d/"):
        stories = site.page(path).all("article")
        assert stories and all(story.all("span", cls="sample-mark") for story in stories), path
    for path, rows in [("forecasts/", "forecast-row"), ("models/model-d/", "forecast-row")]:
        found = site.page(path).all("li", cls=rows)
        assert found and all(row.all("span", cls="sample-mark") for row in found), path
    assert all(entry.all("span", cls="sample-mark") for entry in site.page("corrections/").one("ol", cls="log").all("li"))


# --- Page frame -------------------------------------------------------------------

def test_every_page_shows_the_logo_the_name_and_the_tagline(sites):
    for page in sites["live"].pages():
        head = page.all("header", cls="masthead")[0]
        assert len(head.all("svg", cls="logo")) == 1 and len(page.one("footer").all("svg", cls="logo")) == 1
        assert head.one(cls="brand-name").text == "ObjectiveReport"
        assert head.one("p", cls="brand-line").text == ("Her gün yeni bir analiz" if page.language == "tr" else "One analysis each day")


def test_the_menu_button_opens_the_menu(sites):
    """The script shows the button. Without the script, the links are simply always there."""
    for page in sites["live"].pages():
        button = page.one("button", cls="menu-button")
        assert "hidden" in button.attrs and button.attrs["aria-expanded"] == "false"
        assert page.by_id(button.attrs["aria-controls"]) is page.one("nav", cls="site-nav")


# --- Home page --------------------------------------------------------------------

def test_first_issue_coming_soon(sites):
    page = sites["empty"].page("")
    assert page.one("h2").text == "First issue coming soon"
    assert "Open Forecasts" not in page.one("main").text and "Global Brief" not in page.one("main").text
    assert "No issues have been published yet" in sites["empty"].page("archive/").text


def test_home_shows_the_latest_issue_and_six_before_it(project):
    for day in range(1, 10):
        issue = full_issue(f"2027-01-0{day}")
        issue["headline"] = f"Headline {day}"
        project.add(issue)
    page = project.build().page("")
    story = page.one("article", cls="lead-story")
    assert story.one("h2").text == "Headline 9"
    for words in ("The canal will open late and cost more than planned.", "Model A | Middle East and Black Sea",
                  "January 9, 2027", "1 min read"):
        assert words in story.text
    assert [topic.text for topic in story.all("a", cls="topic")] == ["Middle East", "NATO"]
    assert [card.one("h3").text for card in page.all("article", cls="card")] == [f"Headline {day}" for day in range(8, 2, -1)]
    assert len(page.one("ol", cls="brief-list").all("li")) == 5


def test_a_brief_can_be_the_latest_issue(sites):
    page = sites["live"].page("")
    story = page.one("article", cls="lead-story")
    assert story.one("h2").text == "A Quiet Day in Velmora" and "This issue is a brief" in story.text
    assert len(page.one("ol", cls="brief-list").all("li")) == 5


def test_open_forecasts_show_the_nearest_deadline_first(sites):
    rows = sites["live"].page("").one("ul", cls="forecast-list").all("li")
    deadlines = [row.one("time").attrs["datetime"] for row in rows]
    assert deadlines == ["2027-01-05", "2027-04-15", "2027-05-15", "2027-06-15", "2027-07-15", "2027-08-15"]
    assert "Deadline passed" in rows[0].text and "60%" in rows[0].text
    assert rows[0].one("a").attrs["href"] == f"{BASE}/issues/2026-12-30/#forecast"


def test_no_open_forecasts(project, brief):
    project.add(brief)
    assert "No forecasts are open right now." in project.build().page("").text


# --- Article pages ------------------------------------------------------------------

def test_an_article_has_every_part_in_order(sites):
    page = sites["live"].page("issues/2027-01-04/")
    assert [heading.text for heading in page.all("h2")] == [
        "Key Judgment", "The News", "Analysis", "The Data", "Strongest Counterargument", "Scenarios",
        "Recommended Actions", "Responses", "Editor’s Note", "Forecast", "Global Brief", "Sources", "Corrections", "Disclaimer"]
    head = page.one("header", cls="issue-head").text
    for words in ("Velmora Opens Canal Number 4", "January 4, 2027", "Corrected on January 8, 2027",
                  "Model E | Diplomatic History", "1 min read"):
        assert words in head
    assert "Moderate confidence" in page.one("section", cls="judgment").text


def test_a_subheading_stands_right_above_its_paragraph(sites):
    page = sites["live"].page("issues/2027-01-04/")
    assert [heading.text for heading in page.all("h3", cls="subhead")] == ["Why the Budget Matters"]
    assert "Why the Budget Matters Assessment The budget is too small." in " ".join(page.text.split())


def test_a_brief_has_only_the_brief_parts(sites):
    page = sites["live"].page("issues/2027-01-09/")
    assert [heading.text for heading in page.all("h2")] == ["Global Brief", "Sources", "Disclaimer"]
    assert "What the labels mean" in page.text and "speculation" not in page.text


def test_labels_and_line_styles_match(sites):
    page = sites["live"].page("issues/2027-01-04/")
    styles = {(note.text, note.attrs["class"]) for note in page.all("p", cls="note")}
    for label, style in [("CONFIRMED", "solid"), ("SINGLE-SOURCE", "dashed"), ("DISPUTED", "dotted"),
                         ("Fact", "solid"), ("Assessment", "dashed"), ("Speculation", "dotted")]:
        assert (label, f"note {style}") in styles


def test_citations_lead_to_sources_and_back(sites):
    page = sites["live"].page("issues/2027-01-04/")
    fact = page.one("ul", cls="claims").all("li")[0]
    assert [(link.text, link.attrs["href"], link.attrs["aria-label"]) for link in fact.all("a")] == [
        ("1", "#source-1", "Source 1, Velmora Courier"), ("2", "#source-2", "Source 2, Ostmere Ledger")]
    row = page.by_id("source-3")
    assert row.all("a")[0].attrs["href"] == "#cite-3" and page.by_id("cite-3") is not None
    for words in ("Report s3", "Parliament of Velmora", "January 4, 2027", "Primary document", "Full access"):
        assert words in row.text


def test_table_numbers_and_bars(sites):
    table = sites["live"].page("issues/2027-01-04/").one("table")
    rows = [[cell.text for cell in row.all("th", "td")] for row in table.one("tbody").all("tr")]
    assert rows == [["2025", "1,200", "", "40%"], ["2026", "1,450.5", "", "n/a"]]
    assert [bar.attrs["width"] for bar in table.all("rect", cls="bar-fill")] == ["82.73%", "100.0%"]


def test_scenarios_show_probability_bars(sites):
    scenarios = sites["live"].page("issues/2027-01-04/").all("div", cls="scenario")
    assert [scenario.one("rect", cls="bar-fill").attrs["width"] for scenario in scenarios] == ["60%", "40%"]
    assert "Probability: 60%" in scenarios[0].text and "Early warning signs Work stops." in scenarios[0].text


def test_every_probability_ring_is_filled_to_its_number(sites):
    rings = [dial for name in ("samples", "live") for page in sites[name].pages() for dial in page.all("p", cls="dial")]
    assert len({dial.text for dial in rings}) >= 4
    for dial in rings:
        if dial.text in ("Accuracy: Not enough data.", "İsabet oranı: Yeterli veri yok."):
            assert not dial.all("circle", cls="ring-fill")
            continue
        percent = re.fullmatch("Probability: ([0-9]+)%|Olasılık: %([0-9]+)", dial.text)
        percent = percent[1] or percent[2]
        ring = dial.one("circle", cls="ring-fill").attrs
        assert (ring["stroke-dasharray"], ring["pathlength"]) == (f"{percent} 100", "100")


@pytest.mark.parametrize("day, status, more", [
    ("2027-01-01", "Correct", "This is why it is correct."),
    ("2027-01-02", "Incorrect", "This is why it is incorrect."),
    ("2027-01-03", "Unresolved", "This is why it is unresolved."),
    ("2027-01-04", "Open", ""),
    ("2026-12-30", "Open (deadline passed)", ""),
])
def test_forecast_card_shows_the_result(sites, day, status, more):
    card = sites["live"].page(f"issues/{day}/").one("div", cls="forecast-card")
    assert "Probability: 60%" in card.one("p", cls="dial").text
    assert [name.text for name in card.all("dt")] == ["Deadline", "Status"]
    assert card.all("dd")[1].text == status and more in card.text
    links = [link.attrs["href"] for link in card.all("a")]
    assert links == (["https://news.example/result-1?a=1&b=2"] if day == "2027-01-01" else
                     ["https://news.example/result-2?a=1&b=2"] if day == "2027-01-02" else [])


def test_corrections_appear_on_the_corrected_article_only(sites):
    site = sites["live"]
    assert "The budget figure was wrong. We replaced it with the right one." in site.page("issues/2027-01-04/").text
    assert "The budget figure was wrong." not in site.page("issues/2027-01-05/").text


def test_previous_and_next(sites):
    def neighbors(day: str) -> dict[str, str]:
        return {link.attrs["rel"]: link.attrs["href"].split("/")[-2]
                for link in sites["live"].page(f"issues/{day}/").one("nav", cls="pager").all("a")}
    assert neighbors("2027-01-04") == {"prev": "2027-01-03", "next": "2027-01-05"}
    assert neighbors("2027-01-09") == {"prev": "2027-01-08"}
    assert neighbors("2026-12-30") == {"next": "2027-01-01"}


# --- Archive ------------------------------------------------------------------------

def test_archive_lists_every_issue_newest_first(sites):
    page = sites["live"].page("archive/")
    assert [entry.one("time").attrs["datetime"] for entry in page.all("article")] == [
        "2027-01-09", "2027-01-08", "2027-01-07", "2027-01-06", "2027-01-05", "2027-01-04", "2027-01-03",
        "2027-01-02", "2027-01-01", "2026-12-30"]
    assert [heading.text for heading in page.all("h2")] == ["January 2027", "December 2026"]


def test_archive_filters_match_the_entries(sites):
    """The search script compares these values, so they must be spelled the same way."""
    page = sites["live"].page("archive/")
    choices = {select.attrs["name"]: {option.attrs["value"] for option in select.all("option")} - {""}
               for select in page.all("select")}
    assert len(choices["topic"]) == 7 and len(choices["model"]) == 5 and choices["month"] == {"2027-01", "2026-12"}
    for entry in page.all("article"):
        assert set(entry.attrs["data-topics"].split()) <= choices["topic"]
        assert entry.attrs["data-model"] in choices["model"] | {""}
        assert entry.attrs["data-month"] in choices["month"]


# --- Hostile text -------------------------------------------------------------------

def test_hostile_text_changes_only_the_words(sites):
    """Attack codes in every text must give exactly the same tags as harmless words of the same length."""
    assert sites["hostile"].paths() == sites["harmless"].paths()
    for path in sites["harmless"].paths():
        assert sites["hostile"].page(path).shape() == sites["harmless"].page(path).shape(), path


def test_hostile_text_is_shown_as_plain_words(sites):
    page = sites["hostile"].page("issues/2027-01-04/")
    shown = build.print_style(HOSTILE)
    for place in (page.one("h1"), page.one("h3", cls="subhead"), page.one("title"), page.by_id("source-1"), page.one("div", cls="forecast-card"), page.one("table")):
        assert shown in place.text
    assert "{{ 7*7 }}" in page.text and "&lt;b&gt;" in page.text


def test_no_template_can_switch_off_the_protection():
    for file in (ROOT / "templates").iterdir():
        assert file.suffix in (".html", ".xml")
        assert not re.search(r"\|\s*safe\b|autoescape|\bMarkup\b", file.read_text(encoding="utf-8")), file.name


def test_only_web_addresses_become_links():
    assert build.safe_link("https://news.example/a") == "https://news.example/a"
    for bad in ("javascript:alert(1)", "data:text/html,x", " https://news.example", "//news.example", ""):
        assert build.safe_link(bad) == "#"


# --- When something goes wrong ------------------------------------------------------

def everything_in(folder) -> dict[str, bytes]:
    return {str(file.relative_to(folder)): file.read_bytes() for file in folder.rglob("*") if file.is_file()}


def test_a_failed_build_leaves_the_old_site_alone(project, full):
    project.add(full)
    before = everything_in(project.build().folder)
    project.add({**full_issue("2027-01-07"), "confidence": "very high"})
    with pytest.raises(build.BuildProblem) as problem:
        project.build()
    assert "2027-01-07.json" in str(problem.value) and "confidence" in str(problem.value)
    assert everything_in(project.root / "_site") == before
    assert list(project.root.glob("_build_tmp*")) == []


def test_a_missing_picture_or_style_is_explained(project, full):
    project.add(full)
    before = everything_in(project.build().folder)
    project.write("templates/issue.html", "{{ asset('icons/nothing.png') }}")
    with pytest.raises(build.BuildProblem, match="A template asks for static/icons/nothing.png, but there is no such file."):
        project.build()
    assert everything_in(project.root / "_site") == before


@pytest.mark.parametrize("mistake, line", [("{{ issue.no_such_thing }}", 2), ("{% if %}", 2), ("{{ nothing_here }}", 2)])
def test_a_template_mistake_is_explained(project, full, mistake, line):
    project.add(full)
    before = everything_in(project.build().folder)
    project.write("templates/issue.html", f"<p>\n{mistake}\n</p>")
    with pytest.raises(build.BuildProblem, match=f"There is a mistake in templates/issue.html, line {line}:"):
        project.build()
    assert everything_in(project.root / "_site") == before


def test_the_old_site_comes_back_if_the_swap_fails(project, full, monkeypatch):
    project.add(full)
    before = everything_in(project.build().folder)
    calls = []

    def fail_on_the_second_move(action, *args):
        calls.append(action)
        if len(calls) == 2:
            raise PermissionError("the folder is in use")
        action(*args)

    monkeypatch.setattr(build, "_patiently", fail_on_the_second_move)
    with pytest.raises(PermissionError):
        project.build()
    assert everything_in(project.root / "_site") == before
    assert [item.name for item in project.root.glob("_build_tmp*")] == []


def test_pages_that_no_longer_exist_are_removed(project, full):
    project.add(full)
    project.add(brief_issue("2027-01-06"))
    assert project.build().file("issues/2027-01-06/").is_file()
    (project.root / "content/2027-01-06.json").unlink()
    assert not project.build().file("issues/2027-01-06/").exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such permissions")
def test_github_pages_may_read_the_finished_folder(project):
    assert project.build().folder.stat().st_mode & 0o755 == 0o755


@pytest.mark.parametrize("broken", [False, True])
def test_the_build_command(project, broken):
    """Run build.py the way GitHub does."""
    shutil.copytree(ROOT / "scripts", project.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    for folder in ("templates", "static"):
        shutil.copytree(ROOT / folder, project.root / folder)
    issue = brief_issue("2026-01-05")
    if broken:
        issue["global_brief"].pop()
    project.add(issue)
    done = subprocess.run([sys.executable, "scripts/build.py"], cwd=project.root, capture_output=True, text=True, encoding="utf-8")
    assert "Traceback" not in done.stdout + done.stderr
    if broken:
        assert done.returncode == 1 and "The site was not built." in done.stdout and "2026-01-05.json" in done.stdout
        assert not (project.root / "_site").exists()
    else:
        assert done.returncode == 0 and "Sample issues are not included." in done.stdout
        assert Site(project.root / "_site", BASE_URL).page("issues/2026-01-05/").one("h1").text == "A Quiet Day in Velmora"


# --- Small text helpers -------------------------------------------------------------

@pytest.mark.parametrize("before, after", [
    ('He said "yes" twice.', "He said “yes” twice."),
    ("Velmora's 'new' canal", "Velmora’s ‘new’ canal"),
    ("the '90s and the 1990s", "the ’90s and the 1990s"),
    ('("Yes," they said)', "(“Yes,” they said)"),
    ("Model A met Model F", "Model\u00a0A met Model F"),
    ("by June 30, 2027", "by June\u00a030, 2027"),
    ("in June 2027", "in June 2027"),
    ("30 Haziran 2027'ye kadar", "30\u00a0Haziran 2027’ye kadar"),
    ("<b>5 > 3</b>", "<b>5 > 3</b>"),
])
def test_print_style(before, after):
    assert build.print_style(before) == after


@pytest.mark.parametrize("value, english, turkish", [
    ("2027-01-05", "January 5, 2027", "5 Ocak 2027"), ("2026-12", "December 2026", "Aralık 2026"),
    ("1994", "1994", "1994"), (TODAY, "January 10, 2027", "10 Ocak 2027")])
def test_long_dates(value, english, turkish):
    assert ENGLISH.long_date(value) == english and TURKISH.long_date(value) == turkish


def test_reading_time_counts_what_a_reader_reads(full):
    full["analysis"] = [{"kind": "speculation", "text": "word " * 238, "source_ids": []}]
    minutes = build.reading_minutes(full)
    full["analysis"][0]["text"] = "word " * 238 * 5
    assert minutes == 2 and build.reading_minutes(full) == 6
