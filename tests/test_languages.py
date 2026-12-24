"""Two languages: the words of the site, the button between them, and articles that are not translated yet."""

from __future__ import annotations

import dataclasses
import json
import re
from html.parser import HTMLParser
from xml.etree import ElementTree

import pytest

import build
import languages
import validate
from common import FileProblem, load_config
from conftest import BASE_URL, IN_TURKISH, NOT_TRANSLATED, ROOT, TODAY, brief_issue, every_kind_of_issue, full_issue, turkish_words, withdrawn
from languages import ENGLISH, TURKISH

BASE = "/some-repo"
WORDS = languages.load_words()


# --- The dictionary ---------------------------------------------------------------

def texts_of_the_site() -> set[str]:
    """Every English text in the templates, and every label that build.py puts into a page."""
    env = build.template_reader(ROOT / "templates")
    found = {*build.SOURCE_TYPES.values(), *build.ACCESS.values(), *build.CONFIDENCE.values(), *build.STATUS_LABELS.values(),
             build.NO_VALUE, build.NO_STATEMENT, "CONFIRMED", "SINGLE-SOURCE", "DISPUTED", "Fact", "Assessment", "Speculation"}
    for file in (ROOT / "templates").iterdir():
        for _, _, message in env.extract_translations(file.read_text(encoding="utf-8")):
            found.add(languages.plain_message(message if isinstance(message, str) else message[0]))
    return found


def test_every_text_of_the_site_has_its_turkish_text():
    needed = texts_of_the_site()
    assert len(needed) > 250
    assert needed - set(WORDS) == set(), "Add these texts to data/tr.json"
    assert set(WORDS) - needed == set(), "No page uses these texts. Delete them from data/tr.json"


def test_a_translation_keeps_the_values_and_the_tags():
    for english, turkish in WORDS.items():
        assert sorted(re.findall(r"\{\w+\}|\[\w+\]", english)) == sorted(re.findall(r"\{\w+\}|\[\w+\]", turkish)), english
        assert sorted(re.findall("<[^>]+>", english)) == sorted(re.findall("<[^>]+>", turkish)), english


def test_the_turkish_texts_follow_turkish_rules():
    for english, turkish in WORDS.items():
        words = re.sub("<[^>]+>", "", turkish)
        assert "'" not in words and '"' not in words, f"Use curly quotation marks: {turkish}"
        assert not re.search(r"[0-9]\s?%", words), f"The percent sign comes first in Turkish: {turkish}"
        assert words == words.strip() and "  " not in words, turkish
        assert english[-1:] != "." or words.endswith((".", ".\u201d")), f"The period at the end is missing: {turkish}"


def test_models_and_topics_have_turkish_words():
    for file, names in (("models", ("specialty", "lens", "method", "blind_spot")), ("topics", ("name", "description"))):
        for entry in json.loads((ROOT / f"data/{file}.json").read_text(encoding="utf-8")):
            assert set(entry["tr"]) == set(names) and all(entry["tr"].values())


@pytest.mark.parametrize("text, expected", [
    ({"one": {"Archive": ""}}, "must be a group of English texts"),
    ({"one": ["Archive"]}, "must be a group of English texts"),
    (["Archive"], "must be a group of English texts"),
    ({"one": {"Archive": "Ar\u015fiv"}, "two": {"Archive": "Belgelik"}}, "appears in two groups"),
])
def test_a_mistake_in_the_dictionary_is_explained(project, text, expected):
    project.write("data/tr.json", text)
    with pytest.raises(FileProblem, match=expected):
        languages.load_words(project.root)


# --- No text of a page is forgotten ---------------------------------------------------

class Marked(dict):
    """A dictionary that has every text. It only puts signs around each one."""

    def get(self, text, default=None):
        return f"\u27e6{text}\u27e7"

    def __bool__(self):
        return True


def marked(value, field: str = ""):
    """The same signs around every text of the content."""
    same = {"id", "source_ids", "date", "type", "url", "access", "verification", "kind", "primary_topic", "secondary_topics",
            "lead_model", "model", "confidence", "deadline", "forecast_id", "outcome", "date_resolved", "source_url", "issue", "symbol",
            "withdrawn_on"}
    if isinstance(value, dict):
        return {name: marked(item, name) for name, item in value.items()}
    if isinstance(value, list):
        return [marked(item, field) for item in value]
    return f"\u27e6{value}\u27e7" if isinstance(value, str) and field not in same else value


class Reader(HTMLParser):
    """Collects every text that a person can see or hear, with the place where it stands."""

    def __init__(self):
        super().__init__()
        self.depth, self.unmarked = 0, []

    def read(self, text: str) -> None:
        words = ""
        for piece in re.split("([\u27e6\u27e7])", text):
            self.depth += {"\u27e6": 1, "\u27e7": -1}.get(piece, 0)
            words += " " if self.depth or piece == "⟧" else piece
        self.unmarked += [" ".join(words.split())] if re.search(r"[^\W\d_]", words) else []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        shown = [name for name in attrs if name in ("aria-label", "title", "alt", "data-count", "data-done", "data-failed", "data-status-filter")]
        if tag == "meta" and re.search("description|title|alt|author|site_name", attrs.get("name") or attrs.get("property") or ""):
            shown.append("content")
        for name in shown:
            self.read(attrs[name])

    def handle_data(self, text):
        self.read(text)


@pytest.mark.parametrize("with_issues", [True, False])
def test_no_text_was_forgotten_in_a_template(project, with_issues):
    """Build the Turkish pages with signs around every translated text. A text without signs would stay English forever."""
    if with_issues:
        every_kind_of_issue(project)
        project.add_sample(full_issue("2026-12-29"))
        taken_down = withdrawn(full_issue("2026-12-28")), withdrawn(full_issue("2026-12-27"))
        del taken_down[1]["forecast"]["statement"]
        for issue in taken_down:
            project.add(issue)
            project.add_turkish(turkish_words(issue))
    project.build()
    _, content = validate.run(project.root, links="none", history=False, today=TODAY)
    names = [{**entry, "tr": marked(entry["tr"])} for entry in content.models], [{**entry, "tr": marked(entry["tr"])} for entry in content.topics]
    content = dataclasses.replace(content, models=names[0], topics=names[1], **{
        name: marked(getattr(content, name)) for name in ("issues", "samples", "turkish", "outcomes", "corrections")})
    language = dataclasses.replace(TURKISH, words=Marked(), months=tuple(marked(list(TURKISH.months))))
    data = build.prepare_site(content, include_samples=True, today=TODAY, language=language)
    config = dataclasses.replace(load_config(project.root), site_name="\u27e6Name\u27e7", tagline_tr="\u27e6Tagline\u27e7", report_url="https://example.com/new")
    writer = build.Writer(project.root, project.root / "_marked", config, language, {
        "models": data["models"], "topics": data["topics"], "is_preview": True, "shows_samples": True, "enough_results": 10})
    build.write_pages(writer, data)

    forgotten = {}
    for file in (project.root / "_marked").rglob("*.html"):
        reader = Reader()
        reader.feed(file.read_text(encoding="utf-8"))
        assert reader.depth == 0, file.name
        for text in reader.unmarked:
            # The names of the authors are the same in both languages, and the button shows the name of the other one.
            # A sample shows the addresses of its invented sources as plain text.
            if not re.fullmatch(r"EN|English|desk@example\.com|https://news\.example/\S+|Model\W[A-E]\W*", text):
                forgotten[text] = file.parent.name
    assert forgotten == {}


# --- The button -------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["live", "samples", "empty"])
def test_the_button_leads_to_the_same_page_in_the_other_language(sites, name):
    """It is an ordinary link, so it works without any script."""
    site = sites[name]
    assert site.paths("tr") == ["tr/" + path for path in site.paths("en") if path != "404.html"]
    for path in site.paths():
        button = site.page(path).one("a", cls="language-switch")
        turkish = path.startswith("tr/")
        other = path.removeprefix("tr/") if turkish else "tr/" + ("" if path == "404.html" else path)
        assert button.attrs["href"] == f"{BASE}/{other}", path
        code = "en" if turkish else "tr"
        assert button.attrs["hreflang"] == button.attrs["lang"] == code
        assert button.text == ("EN English" if turkish else "TR T\u00fcrk\u00e7e")


def test_every_link_on_a_page_stays_in_its_language(sites):
    """Only the button, and the Turkish sentence on the "not found" page, may lead to the other language."""
    for path in sites["live"].paths():
        turkish = path.startswith("tr/")
        for link in sites["live"].page(path).one("body").all("a"):
            address = link.attrs["href"]
            if address.startswith(BASE) and address.startswith(f"{BASE}/tr/") != turkish:
                assert "language-switch" in link.attrs.get("class", "") or path == "404.html", f"{path}: {address}"


def named_versions(page) -> dict[str, str]:
    return {link.attrs["hreflang"]: link.attrs["href"] for link in page.all("link", has="hreflang")}


def main_address(page) -> str:
    return next(link.attrs["href"] for link in page.all("link") if link.attrs.get("rel") == "canonical")


def test_search_engines_learn_about_both_versions(sites):
    """Every page names both versions and itself as the main address. A page without a translation names the English one."""
    for path in sites["live"].paths("en"):
        if path == "404.html":
            assert named_versions(sites["live"].page(path)) == {}
            continue
        english, turkish = f"{BASE_URL}/{path}", f"{BASE_URL}/tr/{path}"
        pages = [(sites["live"].page(path), english), (sites["live"].page("tr/" + path), turkish)]
        if path == f"issues/{NOT_TRANSLATED}/":
            assert [(named_versions(page), main_address(page)) for page, _ in pages] == [({}, english)] * 2
        else:
            both = {"en": english, "tr": turkish, "x-default": english}
            assert [(named_versions(page), main_address(page)) for page, _ in pages] == [(both, english), (both, turkish)], path


# --- Turkish pages ------------------------------------------------------------------------

@pytest.mark.parametrize("day", ["2027-01-04", "2027-01-09", "2026-12-30"])
def test_both_versions_of_an_article_have_the_same_parts(sites, day):
    def shape(folder: str) -> list[tuple]:
        main = sites["live"].page(f"{folder}issues/{day}/").one("main")
        neighbors = main.one("nav", cls="pager")  # these articles may have no translation yet
        return [(item.tag, item.parent.tag, tuple(item.attrs), item.attrs.get("class"), item.attrs.get("id"))
                for item in main.everything() if neighbors not in (item, *item.parents())]
    assert shape("") == shape("tr/") and len(shape("")) > 50


def test_a_turkish_article_is_all_in_turkish(sites):
    page = sites["live"].page("tr/issues/2027-01-04/")
    assert [heading.text for heading in page.all("h2")] == [
        "Temel Yarg\u0131", "Geli\u015fmeler", "Analiz", "Veriler", "En G\u00fc\u00e7l\u00fc Kar\u015f\u0131 Arg\u00fcman", "Senaryolar",
        "\u00d6nerilen Ad\u0131mlar", "Yan\u0131tlar", "Edit\u00f6r\u00fcn Notu", "Tahmin", "D\u00fcnya G\u00fcndemi", "Kaynaklar",
        "D\u00fczeltmeler", "Sorumluluk Reddi"]
    for words in ("Velmora 4 Numaral\u0131 Kanal\u0131 A\u00e7\u0131yor", "4 Ocak 2027", "8 Ocak 2027", "Model E | Diplomasi Tarihi", "Olas\u0131l\u0131k: %60",
                  "Orta g\u00fcven d\u00fczeyi", "B\u00fct\u00e7e Neden \u00d6nemli", "Birinci haber.", "\u201cB\u00fct\u00e7e \u00e7ok k\u00fc\u00e7\u00fck.\u201d",
                  "Kanal 30 Haziran 2027\u2019den sonra a\u00e7\u0131lacak.", "B\u00fct\u00e7e rakam\u0131 yanl\u0131\u015ft\u0131. Do\u011frusunu yazd\u0131k."):
        assert words in page.text, words
    english = {build.print_style(text) for text in IN_TURKISH if len(text.split()) > 2}
    assert [text for text in english if text in page.one("main").text] == []
    # Nothing has to be marked as English, apart from the link to the article of the day before.
    assert [[item.attrs.get("class") for item in mark.parents()][:2] for mark in page.one("main").all(has="lang")] == [["headline", "previous"]]
    rows = [[cell.text for cell in row.all("th", "td")] for row in page.one("table").one("tbody").all("tr")]
    assert rows == [["2025", "1.200", "", "%40"], ["2026", "1.450,5", "", WORDS[build.NO_VALUE]]]


def test_the_turkish_home_page(sites):
    page = sites["live"].page("tr/")
    story = page.one("article", cls="lead-story")
    assert story.one("h2").text == "Velmora\u2019da Sakin Bir G\u00fcn" and "9 Ocak 2027" in story.text
    assert [card.one("h3").text for card in page.all("article", cls="card")][:3] == [
        f"Velmora {number} Numaral\u0131 Kanal\u0131 A\u00e7\u0131yor" for number in (8, 7, 6)]
    assert page.one("title").text == "ObjectiveReport: Her g\u00fcn yeni bir analiz"


def test_a_turkish_correction_and_a_turkish_result(sites):
    log = sites["live"].page("tr/corrections/").one("ol", cls="log")
    assert "B\u00fct\u00e7e rakam\u0131 yanl\u0131\u015ft\u0131." in log.text and "Do\u011frusunu yazd\u0131k." in log.text and "The budget" not in log.text
    rows = {row.all("time")[0].attrs["datetime"]: row for row in sites["live"].page("tr/forecasts/").all("li", cls="forecast-row")}
    assert "Tahmin bu y\u00fczden do\u011fru." in rows["2027-01-01"].text
    only_english = rows["2027-01-02"].one("p", cls="explanation").one("span")  # nobody wrote its Turkish text
    assert only_english.attrs["lang"] == "en" and only_english.text == "This is why it is incorrect."


# --- Articles that are not translated yet -----------------------------------------------------

def test_an_article_without_a_turkish_file_says_so(sites):
    site = sites["live"]
    notice = build.print_style(WORDS["This article has no Turkish version yet. Its text is in English."])
    assert [path for path in site.paths() if notice in site.page(path).text] == [f"tr/issues/{NOT_TRANSLATED}/"]
    page = site.page(f"tr/issues/{NOT_TRANSLATED}/")
    assert page.one("h1").text == "Velmora Opens Canal Number 3" and "Temel Yarg\u0131" in page.text  # the frame is Turkish


def test_every_english_text_on_a_turkish_page_is_marked(sites):
    """A screen reader needs this to pronounce the words right."""
    english = {build.print_style(text) for text in IN_TURKISH if len(text.split()) > 1} | {"Velmora Opens Canal Number 3"}
    found = 0
    for path in sites["live"].paths("tr"):
        for element in sites["live"].page(path).one("body").all():
            own_words = " ".join("".join(child for child in element.children if isinstance(child, str)).split())
            if own_words.strip("\u201c\u201d") in english:
                found += 1
                assert "en" in [item.attrs.get("lang") for item in (element, *element.parents())], f"{path}: {own_words}"
    assert found > 25


def test_lists_show_which_articles_are_in_english(sites):
    mark = WORDS["In English"]
    for path in ("tr/", "tr/archive/", "tr/topics/eastern-europe/"):
        stories = sites["live"].page(path).all("article")
        assert {story.all("time")[0].attrs["datetime"] for story in stories if story.all("span", cls="language-mark")} == {NOT_TRANSLATED}, path
        assert all(item.text == mark for story in stories for item in story.all("span", cls="language-mark"))
    assert not [path for path in sites["live"].paths("en") if sites["live"].page(path).all("span", cls="language-mark")]


def test_a_new_turkish_file_changes_the_turkish_page_at_once(project, full):
    project.add(full)
    assert project.build().page("tr/issues/2027-01-05/").one("h1").text == "Velmora Opens a Second Canal"
    project.add_turkish(turkish_words(full))
    site = project.build()
    assert site.page("tr/issues/2027-01-05/").one("h1").text == "Velmora \u0130kinci Bir Kanal A\u00e7\u0131yor"
    assert site.page("issues/2027-01-05/").one("h1").text == "Velmora Opens a Second Canal"
    addresses = [entry[0].text for entry in ElementTree.fromstring((site.folder / "sitemap.xml").read_bytes())]
    assert f"{BASE_URL}/tr/issues/2027-01-05/" in addresses


# --- Words, numbers, and dates ------------------------------------------------------------------

@pytest.mark.parametrize("issue", [full_issue(), brief_issue()], ids=["full", "brief"])
def test_taking_the_words_out_and_putting_them_back_changes_nothing(issue):
    assert languages.with_words(issue, languages.words_of(issue)) == issue
    translated = languages.in_turkish(issue, turkish_words(issue))
    assert languages.words_of(translated) == turkish_words(issue)
    assert translated["sources"] == issue["sources"] and issue in (full_issue(), brief_issue())  # the original stays as it was


def test_the_chart_follows_the_turkish_names_of_its_columns(full):
    table = languages.in_turkish(full, turkish_words(full))["data_table"]
    assert table["chart"] == {"label_column": "Y\u0131l", "value_column": "Gemi"}


def test_numbers_and_percentages():
    assert (ENGLISH.number(1450.5), TURKISH.number(1450.5)) == ("1,450.5", "1.450,5")
    assert (ENGLISH.percent(70), TURKISH.percent(70)) == ("70%", "%70")
    assert languages.numbers_in("It grew 1,200.5 tons in 2027, by 4.5%.", ENGLISH).keys() == {1200.5, 2027, 4.5}
    assert languages.numbers_in("2027'de 1.200,5 ton, yani %4,5 b\u00fcy\u00fcd\u00fc.", TURKISH).keys() == {1200.5, 2027, 4.5}


def test_turkish_reading_time_uses_the_speed_of_turkish_readers(full):
    full["analysis"] = [{"kind": "speculation", "text": "s\u00f6zc\u00fck " * TURKISH.words_per_minute * 5, "source_ids": []}]
    assert build.reading_minutes(full, TURKISH) == 6


def test_the_scripts_get_their_words_from_the_page(sites):
    """The small programs replace [shown] and [address], so both languages need these places."""
    for folder in ("", "tr/"):
        counts = [item.attrs["data-count"] for item in sites["live"].page(f"{folder}archive/").all(has="data-count")]
        assert counts and all("[shown]" in text and "10" in text for text in counts)
        status = sites["live"].page(f"{folder}issues/2027-01-04/").one(has="data-copy-status")
        assert "[address]" in status.attrs["data-failed"] and status.attrs["data-done"]
    code = "".join(file.read_text(encoding="utf-8") for file in (ROOT / "static/js").glob("*.js"))
    assert "[shown]" in code and "[address]" in code
