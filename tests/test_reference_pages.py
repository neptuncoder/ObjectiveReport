"""Topics, models, the forecast record, the text pages, corrections, and "not found"."""

from __future__ import annotations

import json
import re

import pytest

import build
from conftest import BASE_URL, ROOT, brief_issue, full_issue
from languages import load_words

MODELS = json.loads((ROOT / "data/models.json").read_text(encoding="utf-8"))
TOPICS = json.loads((ROOT / "data/topics.json").read_text(encoding="utf-8"))
BASE = "/some-repo"


def words(text: str) -> str:
    """A text the way a page shows it: curly quotation marks and ordinary spaces."""
    return " ".join(build.print_style(text).split())


def days(items) -> list[str]:
    """The date of each story in a list, from top to bottom."""
    return [item.all("time")[0].attrs["datetime"] for item in items]


# --- Topics -----------------------------------------------------------------------

def test_the_topics_page_describes_all_seven_topics(sites):
    rows = sites["live"].page("topics/").one("ul", cls="index").all("li")
    assert [row.one("h2").text for row in rows] == [
        "Middle East", "Western Europe and EU Policy", "Eastern Europe", "NATO", "Russia", "China", "Japan"]
    for row, topic in zip(rows, TOPICS):
        assert words(topic["description"]) in row.text
        assert row.one("h2").one("a").attrs["href"] == f"{BASE}/topics/{build.slug(topic['name'])}/"
    nato, japan = rows[3], rows[6]
    assert "3 issues Latest Velmora Opens Canal Number 8" in nato.text
    assert "1 issue Latest Velmora Opens Canal Number 7" in japan.text


def test_a_topic_page_lists_every_related_issue_newest_first(sites):
    """An issue belongs to its primary topic and to each of its secondary topics."""
    page = sites["live"].page("topics/nato/")
    assert page.one("h1").text == "NATO" and words(TOPICS[3]["description"]) in page.one("p", cls="page-intro").text
    assert page.one("h2").text == "3 Issues"
    assert days(page.all("article")) == ["2027-01-08", "2027-01-04", "2026-12-30"]  # secondary topic in the last one
    assert days(sites["live"].page("topics/russia/").all("article")) == [f"2027-01-0{day}" for day in range(8, 0, -1)]
    assert sites["live"].page("topics/japan/").one("h2").text == "1 Issue"


def test_topics_without_issues_say_so(sites):
    assert sites["empty"].page("topics/").text.count("No issues yet") == 7
    page = sites["empty"].page("topics/china/")
    assert page.one("h2").text == "No Issues Yet" and not page.all("article")


# --- Models -----------------------------------------------------------------------

def test_the_models_page_introduces_all_five(sites):
    rows = sites["live"].page("models/").one("ul", cls="index").all("li")
    assert [row.one("h2").text for row in rows] == ["Model A", "Model B", "Model C", "Model D", "Model E"]
    for row, model in zip(rows, MODELS):
        assert all(words(model[field]) in row.text for field in ("specialty", "method", "blind_spot"))
        assert row.one("svg", cls=build.slug(model["name"]))  # its symbol, in its own color
    for piece in ("2 lead articles", "3 responses", "2 forecasts"):
        assert piece in rows[0].text


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model["name"])
def test_a_model_page_shows_the_specialty_the_method_and_the_blind_spot(sites, model):
    page = sites["live"].page(f"models/{build.slug(model['name'])}/")
    assert page.one("h1").text == model["name"]
    for field in ("specialty", "lens", "method", "blind_spot"):
        assert words(model[field]) in page.one("main").text
    assert [heading.text for heading in page.all("h2")] == [
        "Method", "Known Blind Spot", "Lead Articles", "Responses", "Forecast Record"]


def test_a_model_page_lists_its_articles_responses_and_forecasts(sites):
    page = sites["live"].page("models/model-a/")
    articles, responses, forecasts = (page.by_id(name).parent for name in ("lead-articles", "responses", "forecast-record"))
    assert days(articles.all("article")) == ["2027-01-05", "2026-12-30"]
    assert [(entry.one("h3").one("a").attrs["href"], entry.one("span", cls="byline").text) for entry in responses.all("article")] == [
        (f"{BASE}/issues/2027-01-08/#response-2", "Model D | Geoeconomics"),
        (f"{BASE}/issues/2027-01-04/#response-1", "Model E | Diplomatic History"),
        (f"{BASE}/issues/2027-01-03/#response-2", "Model D | Geoeconomics")]
    assert "“The canal will open late.”" in responses.all("article")[0].text  # the claim that it challenges
    assert days(forecasts.all("li", cls="forecast-row")) == ["2027-01-05", "2026-12-30"]
    assert "Not enough data. Accuracy" in forecasts.text


def test_the_model_pages_together_hold_every_forecast(sites):
    """No forecast may disappear from the record of its author."""
    everything = days(sites["live"].page("forecasts/").all("li", cls="forecast-row"))
    by_model = [day for model in MODELS
                for day in days(sites["live"].page(f"models/{build.slug(model['name'])}/").all("li", cls="forecast-row"))]
    assert len(everything) == 9 and sorted(by_model) == sorted(everything)


def test_a_new_model_page_is_not_empty(sites):
    page = sites["empty"].page("models/model-c/")
    assert "Model C has not led an issue yet." in page.text
    assert "Model C has not challenged another model yet." in page.text
    assert "Not enough data." in page.text


# --- Forecast record ----------------------------------------------------------------

def test_the_record_shows_every_forecast_with_its_result(sites):
    rows = sites["live"].page("forecasts/").all("li", cls="forecast-row")
    assert [(row.all("time")[0].attrs["datetime"], row.one("p", cls="status").text) for row in rows] == [
        *[(f"2027-01-0{day}", "Open") for day in range(8, 3, -1)],
        ("2027-01-03", "Unresolved"), ("2027-01-02", "Incorrect"), ("2027-01-01", "Correct"),
        ("2026-12-30", "Open (deadline passed)")]
    wrong = rows[6]
    for piece in ("Probability: 60%", "The canal will open after June 30, 2027.", "Model C | Europe and Security",
                  "Deadline October 15, 2027", "This is why it is incorrect.", "Recorded on January 9, 2027."):
        assert piece in wrong.text
    assert [link.attrs["href"] for link in wrong.all("a")] == [
        f"{BASE}/issues/2027-01-02/#forecast", "https://news.example/result-2?a=1&b=2"]


def table_rows(page) -> list[list[str]]:
    return [[cell.text for cell in row.all("th", "td")] for row in page.one("table", cls="record").all("tr")]


def test_the_totals_by_model(sites):
    quiet = "Not enough data."
    assert table_rows(sites["live"].page("forecasts/")) == [
        ["Model", "Open", "Correct", "Incorrect", "Unresolved", "Accuracy"],
        ["Model A", "2", "0", "0", "0", quiet], ["Model B", "1", "1", "0", "0", quiet],
        ["Model C", "1", "0", "1", "0", quiet], ["Model D", "1", "0", "0", "1", quiet],
        ["Model E", "1", "0", "0", "0", quiet], ["All models", "6", "1", "1", "1", quiet]]
    head = sites["live"].page("forecasts/").one("div", cls="overall")
    assert head.one("p", cls="dial").text == "Accuracy: Not enough data."
    assert "We show it after 10 resolved forecasts. So far, there are 2." in head.text


def test_the_filter_offers_every_status_and_counts_it(sites):
    """The script shows the rows whose status is the same as the chosen one, so both must use the same words."""
    page = sites["live"].page("forecasts/")
    choices = {item.attrs["data-status"]: item.text for item in page.one("div", cls="status-filter").all("li")}
    assert choices == {"": "9 All", "open": "6 Open", "correct": "1 Correct", "incorrect": "1 Incorrect", "unresolved": "1 Unresolved"}
    rows = [row.attrs["data-forecast"] for row in page.all("li", cls="forecast-row")]
    assert {status: rows.count(status) for status in ("open", "correct", "incorrect", "unresolved")} == {
        "open": 6, "correct": 1, "incorrect": 1, "unresolved": 1}
    assert not page.all("li", cls="forecast-row", has="hidden")  # without the script, everything is shown


def add_results(project, results: dict[str, list[str]]) -> None:
    """Publish one full issue for each result. Each model gets the results that are listed for it."""
    outcomes, day = [], 0
    for model, its_results in results.items():
        for result in its_results:
            day += 1
            issue = full_issue(f"2026-{1 + day // 28:02}-{1 + day % 28:02}")
            others = [name for name in ("Model A", "Model B", "Model C") if name != model]
            issue["lead_model"] = model
            for response, name in zip(issue["responses"], others):
                response["model"] = name
            for source in issue["sources"]:
                source["date"] = "2025-12-31"
            issue["forecast"]["deadline"] = "2026-12-31"
            project.add(issue)
            if result != "open":
                outcomes.append({"forecast_id": issue["forecast"]["id"], "outcome": result, "date_resolved": "2027-01-05",
                                 "explanation": "The register shows it.", "source_url": "https://news.example/register"})
    project.write("data/forecast_outcomes.json", outcomes)


def test_accuracy_appears_after_ten_resolved_forecasts(project):
    """Open and unresolved forecasts do not count. Nine results are not enough, and ten are."""
    add_results(project, {
        "Model A": ["correct"] * 7 + ["incorrect"] * 3 + ["unresolved"] * 2 + ["open"],
        "Model B": ["correct"] * 8 + ["incorrect"] + ["unresolved"] * 4,
    })
    site = project.build()
    rows = table_rows(site.page("forecasts/"))
    assert rows[1] == ["Model A", "1", "7", "3", "2", "70%"]
    assert rows[2] == ["Model B", "0", "8", "1", "4", "Not enough data."]
    assert rows[6] == ["All models", "1", "15", "4", "6", "79%"]
    head = site.page("forecasts/").one("div", cls="overall")
    assert head.one("p", cls="dial").text == "Accuracy: 79%" and "15 of 19 resolved forecasts came true." in head.text
    assert head.one("circle", cls="ring-fill").attrs["stroke-dasharray"] == "79 100"
    assert "70% Accuracy" in site.page("models/model-a/").text
    assert "Not enough data. Accuracy" in site.page("models/model-b/").text
    assert len(site.page("forecasts/").all("li", cls="forecast-row")) == 26  # the wrong ones too


@pytest.mark.parametrize("correct, incorrect, accuracy", [
    (0, 0, None), (9, 0, None), (0, 9, None), (10, 0, 100), (0, 10, 0), (7, 3, 70), (1, 15, 6), (5, 11, 31), (3, 13, 19),
    (199, 1, 99), (1, 299, 1),  # rounding never hides the one exception
])
def test_accuracy_is_rounded_fairly(correct, incorrect, accuracy):
    results = ["correct"] * correct + ["incorrect"] * incorrect + ["unresolved"] * 50 + ["open"] * 50
    assert build.count_results([{"status": result} for result in results])["accuracy"] == accuracy


def test_the_record_before_the_first_forecast(sites, project, brief):
    page = sites["empty"].page("forecasts/")
    assert "No forecasts have been published yet." in page.text and "So far, there are 0." in page.text
    assert not page.all("div", cls="status-filter")
    project.add(brief)
    assert "No forecasts have been published yet." in project.build().page("forecasts/").text


# --- Text pages -----------------------------------------------------------------------

@pytest.mark.parametrize("point, sentence", [
    ("how stories are chosen", "It ranks them by strategic consequence, not by how many headlines they get."),
    ("how sources are checked", "We trace each story to its origin, so ten outlets that repeat one report count as one source."),
    ("which material is excluded", "Think tank reports, commentary, podcasts, and social media posts"),
    ("how raw data is used", "We take the numbers, not the story told about them."),
    ("all analysis is AI-written", "AI models write every analysis on this site."),
    ("a program checks the form", "The program checks the form, not the truth."),
    ("the limits of the approach", "AI makes mistakes."),
    ("no guarantee", "Nobody guarantees the content."),
])
def test_the_methodology_covers_every_required_point(sites, point, sentence):
    assert sentence in sites["empty"].page("methodology/").one("main").text, point


def test_the_labels_mean_the_same_everywhere(sites):
    """The methodology and the help on each article explain the labels in the same words."""
    help_text = {row.one("dt").text: row.one("dd").text
                 for row in sites["live"].page("issues/2027-01-04/").one("details", cls="explain").all("div")}
    key = {row.one("dt").text: (row.one("dd").text, row.one("dt").attrs["class"])
           for section in sites["live"].page("methodology/").all("dl", cls="key") for row in section.all("div")}
    for label, style in [("CONFIRMED", "solid"), ("SINGLE-SOURCE", "dashed"), ("DISPUTED", "dotted")]:
        assert key[label] == (help_text[label], f"note {style}")
    assert [key[label][1] for label in ("Fact", "Assessment", "Speculation")] == ["note solid", "note dashed", "note dotted"]


def test_about_says_who_writes_and_how_to_reach_us(sites):
    page = sites["empty"].page("about/")
    assert "Five AI models write under code names" in page.text and "it may contain errors" in page.one("main").text
    addresses = [link.attrs["href"] for link in page.one("main").all("a")]
    assert {"mailto:desk@example.com", f"{BASE}/feed.xml", f"{BASE}/disclaimer/"} <= set(addresses)


def test_without_an_address_nobody_is_asked_to_write(project):
    settings = project.root / "config.yaml"
    settings.write_text(settings.read_text(encoding="utf-8").replace("desk@example.com", ""), encoding="utf-8")
    project.add(full_issue("2027-01-05"))
    site = project.build()
    asks = ["Write to", "please tell us", "Tell us", "report it on GitHub"]
    asks += [re.split("[{<]", turkish)[0].strip() for text, turkish in load_words().items() if any(ask in text for ask in asks)]
    assert [(path, ask) for path in site.paths() for ask in asks if ask and ask in site.page(path).text] == []
    assert "mailto:" not in "".join(site.file(path).read_text(encoding="utf-8") for path in site.paths())
    assert site.page("about/").by_id("contact").text == "New Issues"
    assert site.page("corrections/").one("p", cls="page-intro").text.endswith("record the change here.")


def test_readers_can_report_an_error_on_github_instead(project):
    """The publisher does not have to show an email address."""
    settings, page = project.root / "config.yaml", "https://github.com/someone/some-repo/issues/new"
    settings.write_text(settings.read_text(encoding="utf-8").replace('contact_email: "desk@example.com"', f'report_url: "{page}"'), encoding="utf-8")
    site = project.build()
    for path in ("about/", "corrections/", "disclaimer/", "tr/about/", "tr/corrections/", "tr/disclaimer/"):
        link = next(link for link in site.page(path).one("main").all("a") if link.attrs["href"] == page)
        assert "GitHub" in link.text and "noopener" in link.attrs["rel"], path
    assert "mailto:" not in "".join(site.file(path).read_text(encoding="utf-8") for path in site.paths())


# --- Corrections ----------------------------------------------------------------------

def test_the_corrections_log_shows_the_newest_first(project):
    for day in ("2027-01-04", "2027-01-05", "2027-01-06"):
        project.add({**full_issue(day), "headline": f"Headline of {day}"} if day != "2027-01-06" else brief_issue(day))
    project.write("data/corrections.json", [
        {"date": "2027-01-06", "issue": "2027-01-05", "what_was_wrong": "Wrong one.", "what_changed": "Change one."},
        {"date": "2027-01-08", "issue": "2027-01-04", "what_was_wrong": "Wrong two.", "what_changed": "Change two."},
        {"date": "2027-01-07", "issue": "2027-01-05", "what_was_wrong": "Wrong three.", "what_changed": "Change three."},
    ])
    entries = project.build().page("corrections/").one("ol", cls="log").all("li")
    assert [(entry.one("time").text, entry.one("h2").text, [part.text for part in entry.all("dt", "dd")]) for entry in entries] == [
        ("January 8, 2027", "Headline of 2027-01-04", ["What was wrong", "Wrong two.", "What changed", "Change two."]),
        ("January 7, 2027", "Headline of 2027-01-05", ["What was wrong", "Wrong three.", "What changed", "Change three."]),
        ("January 6, 2027", "Headline of 2027-01-05", ["What was wrong", "Wrong one.", "What changed", "Change one."])]
    assert [entry.one("a").attrs["href"] for entry in entries] == [
        f"{BASE}/issues/2027-01-04/", f"{BASE}/issues/2027-01-05/", f"{BASE}/issues/2027-01-05/"]


def test_no_corrections_yet(sites):
    assert "No corrections have been made yet." in sites["empty"].page("corrections/").text


# --- Not found --------------------------------------------------------------------------

def test_the_not_found_page_works_from_any_address(sites):
    """GitHub Pages shows this file for every wrong address, so its links may not depend on where it is."""
    page = sites["live"].page("404.html")
    assert page.one("h1").text == "Page Not Found"
    links = [link.attrs["href"] for link in page.one("main").all("a")]
    assert links == [f"{BASE}/", f"{BASE}/archive/", f"{BASE}/tr/"]
    assert page.one("main").one("p", has="lang").attrs["lang"] == "tr"  # one page for both languages
    assert BASE_URL + "/404.html" not in (sites["live"].folder / "sitemap.xml").read_text(encoding="utf-8")
    assert not sites["live"].file("tr/404.html").exists()


# --- Scripts and pages belong together ------------------------------------------------------

def test_scripts_find_what_they_look_for(sites):
    """A script that looks for a marker nobody uses would fail without any message."""
    pages = [page for page in sites["live"].pages()]
    present = {name for page in pages for element in page.all() for name in element.attrs if name.startswith("data-")}
    ids = {element.attrs["id"] for page in pages for element in page.all(has="id")}
    for file in (ROOT / "static/js").glob("*.js"):
        code = file.read_text(encoding="utf-8")
        looked_for = set(re.findall(r"\[(data-[a-z-]+)", code))
        assert looked_for or file.name == "menu.js", file.name
        assert looked_for <= present, f"{file.name} looks for {sorted(looked_for - present)}"
        assert set(re.findall(r'getElementById\("([^"]+)"\)', code)) <= ids, file.name
        assert any(f"js/{file.name}?" in script.attrs["src"] for page in pages for script in page.all("script")), file.name
