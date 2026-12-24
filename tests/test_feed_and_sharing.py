"""The RSS feed, the sitemap, and what other websites show when someone shares a page."""

from __future__ import annotations

import html
import re
import struct
from collections import Counter
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from xml.etree import ElementTree

import pytest

import build
from conftest import BASE_URL, HOSTILE, NOT_TRANSLATED, ROOT, brief_issue

ATOM, DC, MAP = "{http://www.w3.org/2005/Atom}", "{http://purl.org/dc/elements/1.1/}", "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def feed(site, name: str = "feed.xml") -> ElementTree.Element:
    """Read the feed the way a news reader does. Bad XML stops the test here."""
    root = ElementTree.fromstring((site.folder / name).read_bytes())
    assert root.tag == "rss" and root.attrib["version"] == "2.0" and len(root) == 1
    return root[0]


def tags_in(text: str) -> list[str]:
    """The tags that a news reader would find if it showed this text as a web page."""
    found = []
    reader = HTMLParser()
    reader.handle_starttag = lambda tag, attrs: found.append(tag)
    reader.handle_comment = lambda text: found.append("comment")
    reader.feed(text)
    reader.close()
    return found


# --- RSS ------------------------------------------------------------------------------

def test_the_feed_introduces_the_site(sites):
    channel = feed(sites["live"])
    assert channel.findtext("title") == "ObjectiveReport" and channel.findtext("link") == f"{BASE_URL}/"
    assert channel.findtext("description").startswith("One analysis each day. AI models write every analysis. For information only")
    assert channel.findtext("language") == "en-US"
    assert channel.find(f"{ATOM}link").attrib == {"href": f"{BASE_URL}/feed.xml", "rel": "self", "type": "application/rss+xml"}


def test_the_feed_lists_the_issues_newest_first(sites):
    items = feed(sites["live"]).findall("item")
    links = [item.findtext("link") for item in items]
    assert links == [f"{BASE_URL}/issues/{day}/" for day in
                     [*(f"2027-01-0{number}" for number in range(9, 0, -1)), "2026-12-30"]]
    assert [item.findtext("guid") for item in items] == links
    assert [parsedate_to_datetime(item.findtext("pubDate")).date().isoformat() for item in items] == [
        link.split("/")[-2] for link in links]
    fourth = items[5]  # January 4
    assert fourth.findtext("title") == "Velmora Opens Canal Number 4"
    assert fourth.findtext("description") == "The canal will open late and cost more than planned."
    assert fourth.findtext(f"{DC}creator") == "Model E | Diplomatic History"
    assert [category.text for category in fourth.findall("category")] == ["NATO", "Russia"]
    assert items[0].find(f"{DC}creator") is None  # a brief has no lead author


def test_the_turkish_feed_has_only_turkish_articles(sites):
    channel, english = feed(sites["live"], "tr/feed.xml"), feed(sites["live"])
    assert channel.findtext("language") == "tr" and channel.findtext("link") == f"{BASE_URL}/tr/"
    assert channel.find(f"{ATOM}link").attrib["href"] == f"{BASE_URL}/tr/feed.xml"
    assert channel.findtext("description").startswith("Her gün yeni bir analiz. ") and "analysis" not in channel.findtext("description")
    links = [item.findtext("link") for item in english.findall("item")]
    items = {item.findtext("link"): item for item in channel.findall("item")}
    assert list(items) == [link.replace("/issues/", "/tr/issues/") for link in links if NOT_TRANSLATED not in link]
    fourth = items[f"{BASE_URL}/tr/issues/2027-01-04/"]
    assert fourth.findtext("title") == "Velmora 4 Numaralı Kanalı Açıyor"
    assert fourth.findtext("description") == "Kanal geç açılacak ve planlanandan pahalıya mal olacak."
    assert fourth.findtext(f"{DC}creator") == "Model E | Diplomasi Tarihi"
    assert [category.text for category in fourth.findall("category")] == ["NATO", "Rusya"]


def test_the_dates_in_the_feed_have_the_right_format():
    from datetime import date
    assert build.feed_date(date(2027, 1, 5)) == "Tue, 05 Jan 2027 12:00:00 GMT"


def test_the_feed_holds_thirty_issues_at_most(project):
    for number in range(35):
        project.add(brief_issue(f"2026-{1 + number // 28:02}-{1 + number % 28:02}") | {"sources": [
            {**source, "date": "2025-12-31"} for source in brief_issue()["sources"]]})
    items = feed(project.build()).findall("item")
    assert len(items) == 30 and items[0].findtext("link").endswith("/2026-02-07/")


def test_an_empty_feed_is_still_a_feed(sites):
    channel = feed(sites["empty"])
    assert channel.findtext("title") == "ObjectiveReport" and not channel.findall("item")


def test_hostile_text_stays_text_in_every_news_reader(sites):
    """Readers show a description as a web page. Some do that with titles too, and some do not."""
    assert tags_in(HOSTILE)  # the attack would work without protection
    for item in [item for name in ("feed.xml", "tr/feed.xml") for item in feed(sites["hostile"], name).findall("item")]:
        description = item.findtext("description")
        assert tags_in(description) == [] and "alert(1)" in description
        assert build.print_style(HOSTILE)[:20] in html.unescape(description)
        title = item.findtext("title")
        assert tags_in(title) == [] and "<" not in title and "alert(1)" in title


def test_ordinary_punctuation_is_easy_to_read_in_the_feed(project, brief):
    brief["headline"] = 'Velmora & Ostmere Say "No" to a 5% Fee'
    brief["global_brief"][0]["text"] = 'The ministers of Velmora & Ostmere said "no" to the fee.'
    project.add(brief)
    item = feed(project.build()).find("item")
    assert item.findtext("title") == "Velmora & Ostmere Say “No” to a 5% Fee"
    assert html.unescape(item.findtext("description")) == "The ministers of Velmora & Ostmere said “no” to the fee."


def test_samples_are_marked_in_the_preview_feed_only(sites):
    titles = [item.findtext("title") for item in feed(sites["samples"]).findall("item")]
    assert titles and all(title.startswith("SAMPLE: ") for title in titles)
    assert "SAMPLE" not in (sites["live"].folder / "feed.xml").read_text(encoding="utf-8")


def test_the_feed_is_readable_in_a_browser(sites):
    """Without its own styles, a browser would show the feed as raw code."""
    site = sites["live"]
    text = (site.folder / "feed.xml").read_text(encoding="utf-8")
    styles = re.findall(r'<\?xml-stylesheet type="text/css" href="/some-repo/(static/css/[a-z]+\.css)\?v=[0-9a-f]{10}"\?>', text)
    assert styles == ["static/css/site.css", "static/css/feed.css"]  # the colors and fonts first
    assert all((site.folder / name).is_file() for name in styles)


def test_every_page_tells_news_readers_where_the_feed_is(sites):
    for page in sites["live"].pages():
        link = next(link for link in page.all("link") if link.attrs.get("type") == "application/rss+xml")
        folder = "tr/" if page.language == "tr" else ""
        assert link.attrs["rel"] == "alternate" and link.attrs["href"] == f"/some-repo/{folder}feed.xml"


# --- Sitemap ----------------------------------------------------------------------------

def sitemap(site) -> dict[str, str | None]:
    root = ElementTree.fromstring((site.folder / "sitemap.xml").read_bytes())
    assert root.tag == f"{MAP}urlset"
    entries = [(entry.findtext(f"{MAP}loc"), entry.findtext(f"{MAP}lastmod")) for entry in root]
    assert len(entries) == len(dict(entries))  # no page is listed twice
    return dict(entries)


def test_the_sitemap_lists_every_page_that_search_engines_may_show(sites):
    for name in ("live", "empty", "samples"):
        hidden = ("404.html", f"tr/issues/{NOT_TRANSLATED}/")  # the second one has the same English text as the main page
        expected = {f"{BASE_URL}/{path}" for path in sites[name].paths() if path not in hidden and "/sample-" not in path}
        assert set(sitemap(sites[name])) == expected, name


def test_the_sitemap_says_when_an_article_changed(sites):
    changed = sitemap(sites["live"])
    assert changed[f"{BASE_URL}/issues/2027-01-05/"] == "2027-01-05"
    assert changed[f"{BASE_URL}/issues/2027-01-04/"] == "2027-01-08"  # the day of its correction
    assert changed[f"{BASE_URL}/about/"] is None


# --- Sharing --------------------------------------------------------------------------------

def sharing(page) -> dict[str, str]:
    return {meta.attrs.get("property") or meta.attrs.get("name"): meta.attrs["content"]
            for meta in page.all("meta") if "content" in meta.attrs and "http-equiv" not in meta.attrs}


@pytest.mark.parametrize("name", ["live", "samples", "empty"])
def test_every_page_can_be_shared(sites, name):
    for path in sites[name].paths():
        page = sites[name].page(path)
        facts = sharing(page)
        assert facts["og:url"] == f"{BASE_URL}/{path}" and facts["og:image"] == f"{BASE_URL}/static/icons/share.png"
        assert facts["og:site_name"] == "ObjectiveReport" and facts["twitter:card"] == "summary_large_image"
        assert facts["og:title"].strip() and facts["og:description"] == facts["description"], path
        is_article = "issues/" in path and "2026-12-17" not in path  # that sample is only the notice of a withdrawn article
        assert facts["og:type"] == ("article" if is_article else "website"), path
        assert facts["og:locale"] == ("tr_TR" if path.startswith("tr/") else "en_US"), path


def test_a_shared_article_shows_its_headline_its_date_and_its_author(sites):
    facts = sharing(sites["live"].page("issues/2027-01-04/"))
    assert facts["og:title"] == "Velmora Opens Canal Number 4"
    assert facts["og:description"] == "The canal will open late and cost more than planned."
    assert facts["article:published_time"] == "2027-01-04" and facts["author"] == "Model E | Diplomatic History"


def test_a_shared_sample_is_marked(sites):
    assert sharing(sites["samples"].page("issues/sample-2026-12-21/"))["og:title"].startswith("SAMPLE")


def picture_size(file) -> tuple[int, int]:
    data = file.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{file.name} is not a PNG picture"
    return struct.unpack(">II", data[16:24])


def test_the_pictures_have_the_sizes_that_the_pages_promise(sites):
    facts = sharing(sites["live"].page(""))
    assert picture_size(ROOT / "static/icons/share.png") == (int(facts["og:image:width"]), int(facts["og:image:height"])) == (1200, 630)
    assert picture_size(ROOT / "static/icons/touch-icon.png") == (180, 180)
    assert (ROOT / "static/icons/share.png").stat().st_size < 300_000


def test_every_reference_page_has_its_own_description(sites):
    pages = {path: sharing(sites["live"].page(path))["description"] for path in sites["live"].paths() if "issues/" not in path}
    assert [text for text, count in Counter(pages.values()).items() if count > 1] == []
    for path, text in pages.items():
        assert 20 <= len(text) <= 220 and re.search(r"[.!?]$", text), f"{path}: {text}"
