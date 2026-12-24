"""Every finished page must be well made: valid, safe, and usable by everyone.

Each test looks at every page of four sites, in English and in Turkish: the preview
with the samples, a site with every kind of issue, a site full of hostile text, and
an empty site.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date

import pytest

from languages import load_words

TURKISH = load_words()
SITES = ["samples", "live", "hostile", "empty"]


@pytest.fixture(params=SITES)
def site(request, sites):
    return sites[request.param]


def no_problems(problems: list[str]) -> None:
    assert not problems, "\n".join(problems[:20])


# --- Correct pages ------------------------------------------------------------

def test_tags_are_complete_and_in_allowed_places(site):
    no_problems([f"{page.path}: {mistake}" for page in site.pages() for mistake in page.mistakes])


def test_every_page_has_the_basics(site):
    problems, titles = [], Counter()
    for path in site.paths():
        page = site.page(path)
        title = page.one("title").text
        titles[page.language, title] += 1
        meta = {item.attrs.get("name"): item.attrs.get("content", "") for item in page.all("meta")}
        lost = path == "404.html"  # this page has no address of its own
        private = lost or "/sample-" in path  # search engines must skip these
        own = f"{site.base_url}/{path}"
        checks = {
            "is not marked as a modern web page": page.doctype == "DOCTYPE html",
            "does not say which language it is in": page.language == ("tr" if path.startswith("tr/") else "en-US"),
            "has no title": bool(title),
            "has no description": bool(meta.get("description", "").strip()),
            "does not adapt to phones": "width=device-width" in meta.get("viewport", ""),
            "blocks zooming": not re.search("user-scalable|maximum-scale", meta.get("viewport", "")),
            # An article that is not translated yet names its English page. test_languages.py checks which ones do.
            "has the wrong main address": canonical(page) in ({None} if lost else {own, own.replace("/tr/issues/", "/issues/")}),
            "gives search engines the wrong advice": meta.get("robots") == ("noindex" if private else None),
        }
        problems += [f"{page.path} {problem}" for problem, good in checks.items() if not good]
    problems += [f"{count} pages share the title {title!r}" for (_, title), count in titles.items() if count > 1]
    no_problems(problems)


def canonical(page) -> str | None:
    return next((link.attrs["href"] for link in page.all("link") if link.attrs.get("rel") == "canonical"), None)


def test_headings_are_in_order(site):
    problems = []
    for page in site.pages():
        headings = page.all("h1", "h2", "h3", "h4", "h5", "h6")
        levels = [int(heading.tag[1]) for heading in headings]
        if levels.count(1) != 1:
            problems.append(f"{page.path} has {levels.count(1)} main headings")
        problems += [f"{page.path}: {heading} is empty" for heading in headings if not heading.text]
        problems += [f"{page.path}: heading {headings[i + 1].text!r} skips a level"
                     for i in range(len(levels) - 1) if levels[i + 1] > levels[i] + 1]
    no_problems(problems)


def test_ids_are_unique_and_references_lead_somewhere(site):
    problems = []
    for page in site.pages():
        ids = Counter(element.attrs["id"] for element in page.all(has="id"))
        problems += [f"{page.path}: the id {name} is used {count} times" for name, count in ids.items() if count > 1]
        for attribute in ("for", "aria-labelledby", "aria-describedby", "aria-controls"):
            for element in page.all(has=attribute):
                problems += [f"{page.path}: {element} points to {name}, which does not exist"
                             for name in element.attrs[attribute].split() if name not in ids]
    no_problems(problems)


def test_dates_are_real_dates(site):
    problems = []
    for page in site.pages():
        for element in page.all("time"):
            value = element.attrs.get("datetime", "")
            try:
                date.fromisoformat({4: value + "-01-01", 7: value + "-01"}.get(len(value), value))
            except ValueError:
                problems.append(f"{page.path}: {value!r} is not a date")
    no_problems(problems)


# --- Usable with a keyboard and a screen reader ---------------------------------

def test_page_areas_are_marked(site):
    problems = []
    for page in site.pages():
        for tag in ("main", "footer"):
            if len(page.all(tag)) != 1:
                problems.append(f"{page.path} needs exactly one <{tag}>")
        names = [nav.attrs.get("aria-label", "") for nav in page.all("nav")]
        if "" in names or len(names) != len(set(names)):
            problems.append(f"{page.path}: every menu needs its own name, but they are {names}")
        first = page.one("body").all("a")[0]
        if first.attrs["href"] != "#main" or page.one("main").attrs["id"] != "main":
            problems.append(f"{page.path}: the first link must jump to the main content")
    no_problems(problems)


def test_links_and_buttons_have_names(site):
    problems = []
    for page in site.pages():
        for element in page.all("a", "button"):
            if not (element.attrs.get("aria-label", "").strip() or element.text):
                problems.append(f"{page.path}: {element} has no name")
            if element.tag == "a" and not element.attrs.get("href"):
                problems.append(f"{page.path}: {element} leads nowhere")
            if element.tag == "button" and element.attrs.get("type") not in ("button", "reset"):
                problems.append(f"{page.path}: {element} has no type")
    no_problems(problems)


def test_form_fields_have_labels(site):
    problems = []
    for page in site.pages():
        labels = {label.attrs.get("for") for label in page.all("label") if label.text}
        problems += [f"{page.path}: {field} has no label" for field in page.all("input", "select", "textarea")
                     if field.attrs.get("id") not in labels]
    no_problems(problems)


def test_drawings_are_hidden_from_screen_readers(site):
    """Symbols and bars repeat what the words next to them already say."""
    problems = []
    for page in site.pages():
        problems += [f"{page.path}: {image} has no text description" for image in page.all("img") if "alt" not in image.attrs]
        problems += [f"{page.path}: a drawing is not hidden from screen readers" for drawing in page.all("svg")
                     if drawing.attrs.get("aria-hidden") != "true"]
    no_problems(problems)


def test_tables_have_names_and_headings(sites):
    tables = [table for site in sites.values() for page in site.pages() for table in page.all("table")]
    assert tables
    for table in tables:
        assert table.attrs.get("aria-labelledby")
        assert all(cell.attrs.get("scope") in ("col", "row") for cell in table.all("th"))
        widths = {sum(int(cell.attrs.get("colspan", 1)) for cell in row.all("td", "th")) for row in table.all("tr")}
        assert len(widths) == 1, "Every row of the table must have the same number of cells"


@pytest.mark.parametrize("path, marked", [
    ("archive/", [("Archive", "page")]), ("topics/", [("Topics", "page")]), ("topics/nato/", [("Topics", "true")]),
    ("models/", [("Models", "page")]), ("models/model-a/", [("Models", "true")]), ("forecasts/", [("Forecasts", "page")]),
    ("methodology/", [("Methodology", "page")]), ("about/", [("About", "page")]), ("404.html", []),
    ("tr/archive/", [("Arşiv", "page")]), ("tr/topics/nato/", [("Konular", "true")]),
])
def test_the_menu_marks_the_current_page(sites, path, marked):
    """A page inside a section, such as one topic, marks its section with "true" instead of "page"."""
    menu = sites["live"].page(path).one("nav", cls="site-nav")
    assert [(link.text, link.attrs["aria-current"]) for link in menu.all("a", has="aria-current")] == marked


def test_dark_mode_is_ready_before_the_page_appears(site):
    """A script that waits would show a white flash before a dark page."""
    problems = []
    for page in site.pages():
        first, switch = page.one("head").all("script")[0], page.one("button", has="data-theme-switch")
        name = TURKISH["Dark mode"] if page.language == "tr" else "Dark mode"
        if "/static/js/theme.js?" not in first.attrs["src"] or {"defer", "async", "type"} & set(first.attrs):
            problems.append(f"{page.path}: theme.js must be the first script, and nothing may delay it")
        if (switch.attrs["role"], switch.attrs["aria-label"]) != ("switch", name) or "aria-checked" not in switch.attrs:
            problems.append(f"{page.path}: a screen reader cannot tell what the dark mode switch does")
        if "hidden" not in switch.attrs:
            problems.append(f"{page.path}: the switch shows up even if scripts are turned off, but then it does nothing")
    no_problems(problems)


# --- Safe and private -----------------------------------------------------------

def test_only_our_own_files_are_loaded(site):
    """No tracking, no outside fonts, no outside scripts."""
    problems = []
    for page in site.pages():
        for element in page.all():
            if element.tag in ("iframe", "object", "embed", "audio", "video", "img"):
                problems.append(f"{page.path}: {element} is not used on this site")
            address = element.attrs.get("src") or (element.attrs.get("href") if element.tag == "link" else "") or ""
            only_named = element.attrs.get("rel") == "canonical" or "hreflang" in element.attrs  # nothing is loaded from there
            if address and not only_named and not address.startswith(site.base_path + "/"):
                problems.append(f"{page.path}: {element.tag} loads {address}")
    no_problems(problems)


def test_no_script_or_style_is_written_into_a_page(site):
    """The security rule on each page blocks these, and hostile text could hide in them."""
    problems = []
    for page in site.pages():
        rules = [meta.attrs["content"] for meta in page.all("meta") if meta.attrs.get("http-equiv") == "Content-Security-Policy"]
        if len(rules) != 1 or "default-src 'none'" not in rules[0] or "unsafe" in rules[0]:
            problems.append(f"{page.path} has no strict security rule")
        for element in page.all():
            if element.tag == "style" or (element.tag == "script" and (element.text or "src" not in element.attrs)):
                problems.append(f"{page.path}: a {element.tag} is written directly into the page")
            problems += [f"{page.path}: {element} has the attribute {name}" for name in element.attrs
                         if name == "style" or name.startswith("on")]
    no_problems(problems)


def test_links_to_other_websites_are_safe(site):
    problems = []
    for page in site.pages():
        for link in page.all("a"):
            address = link.attrs["href"]
            if address.startswith(("http://", "https://")):
                if "noopener" not in link.attrs.get("rel", ""):
                    problems.append(f"{page.path}: {address} needs rel=noopener")
            elif not address.startswith(("#", "/", "mailto:")):
                problems.append(f"{page.path}: {address} is not an ordinary link")
    no_problems(problems)
