"""A small, strict reader for finished web pages. Only the tests use it.

A browser quietly repairs a broken page. This reader does not. It writes down
every mistake, so that a test can point at it.
"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from typing import Iterator

# Tags that never have a closing tag.
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

# Tags that may hold only words and small pieces, never whole blocks.
WORDS_ONLY = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "span", "strong", "em", "sup", "time", "button", "label", "summary"}
BLOCKS = {"address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figure", "footer", "form",
          "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "section", "table", "ul"}

# Tags that may have only certain tags directly inside them.
CHILDREN = {
    "ul": {"li"}, "ol": {"li"}, "dl": {"div", "dt", "dd"}, "select": {"option", "optgroup"},
    "table": {"caption", "colgroup", "thead", "tbody", "tfoot"}, "thead": {"tr"}, "tbody": {"tr"}, "tfoot": {"tr"},
    "tr": {"td", "th"},
}


class Element:
    """One tag on a page, with everything inside it."""

    def __init__(self, tag: str, attrs: dict[str, str], parent: "Element | None"):
        self.tag, self.attrs, self.parent = tag, attrs, parent
        self.children: list[Element | str] = []

    def __repr__(self) -> str:
        name = "".join(f' {key}="{value}"' for key, value in self.attrs.items() if key in ("id", "class", "href"))
        return f"<{self.tag}{name}>"

    def everything(self) -> Iterator["Element"]:
        """Every tag inside this one, from top to bottom."""
        for child in self.children:
            if isinstance(child, Element):
                yield child
                yield from child.everything()

    def all(self, *tags: str, cls: str = "", has: str = "") -> list["Element"]:
        """The tags inside this one that have a certain name, class, or attribute."""
        return [
            element for element in self.everything()
            if (not tags or element.tag in tags)
            and (not cls or cls in element.attrs.get("class", "").split())
            and (not has or has in element.attrs)
        ]

    def one(self, *tags: str, cls: str = "", has: str = "") -> "Element":
        found = self.all(*tags, cls=cls, has=has)
        assert len(found) == 1, f"Expected one {tags or cls or has} but found {len(found)}: {found}"
        return found[0]

    def parents(self) -> Iterator["Element"]:
        element = self.parent
        while element is not None:
            yield element
            element = element.parent

    @property
    def text(self) -> str:
        """The words inside, with ordinary single spaces."""
        return " ".join(self._words().split())

    def _words(self) -> str:
        return "".join(child if isinstance(child, str) else child._words() for child in self.children)


class Page(HTMLParser):
    """One finished page."""

    def __init__(self, file: Path, path: str):
        super().__init__(convert_charrefs=True)
        self.path = path or "the home page"
        self.doctype = ""
        self.mistakes: list[str] = []
        self.top = Element("page", {}, None)
        self._open = self.top
        self.feed(file.read_text(encoding="utf-8"))
        self.close()
        if self._open is not self.top:
            self.mistakes.append(f"{self._open} is never closed")

    def all(self, *tags: str, cls: str = "", has: str = "") -> list[Element]:
        return self.top.all(*tags, cls=cls, has=has)

    def one(self, *tags: str, cls: str = "", has: str = "") -> Element:
        return self.top.one(*tags, cls=cls, has=has)

    def by_id(self, name: str) -> Element | None:
        return next((element for element in self.all(has="id") if element.attrs["id"] == name), None)

    @property
    def text(self) -> str:
        return self.one("body").text

    @property
    def language(self) -> str:
        return self.one("html").attrs.get("lang", "")

    def shape(self) -> list[tuple]:
        """The page without its words: every tag, the names of its attributes, and what it sits in."""
        return [
            (element.tag, element.parent.tag, tuple(element.attrs), element.attrs.get("class"))
            for element in self.top.everything()
        ]

    # The methods below are called by Python's own HTML reader.

    def handle_decl(self, decl: str) -> None:
        self.doctype = decl

    def handle_starttag(self, tag: str, attrs: list) -> None:
        element = self._add(tag, attrs)
        if tag not in VOID:
            self._open = element

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        element = self._add(tag, attrs)
        if tag not in VOID and not any(parent.tag == "svg" for parent in element.parents()):
            self.mistakes.append(f"{element} is closed with a slash, which browsers ignore")

    def handle_endtag(self, tag: str) -> None:
        if self._open.tag != tag:
            self.mistakes.append(f"</{tag}> closes {self._open}")
            return
        self._open = self._open.parent

    def handle_data(self, data: str) -> None:
        self._open.children.append(data)
        if data.strip() and self._open.tag in CHILDREN:
            self.mistakes.append(f"the words {data.strip()[:30]!r} are directly inside {self._open}")

    def _add(self, tag: str, attrs: list) -> Element:
        names = [name for name, _ in attrs]
        element = Element(tag, {name: value or "" for name, value in attrs}, self._open)
        if len(names) != len(set(names)):
            self.mistakes.append(f"{element} has the same attribute twice")
        if tag in BLOCKS:
            for parent in element.parents():
                if parent.tag in WORDS_ONLY:
                    self.mistakes.append(f"{element} is not allowed inside {parent}")
        if tag in ("a", "button") and any(parent.tag in ("a", "button") for parent in element.parents()):
            self.mistakes.append(f"{element} is inside another link or button")
        if self._open.tag in CHILDREN and tag not in CHILDREN[self._open.tag]:
            self.mistakes.append(f"{element} is not allowed directly inside {self._open}")
        self._open.children.append(element)
        return element


class Site:
    """A finished site in a folder."""

    def __init__(self, folder: Path, base_url: str):
        self.folder, self.base_url = folder, base_url
        self.base_path = "/" + base_url.split("/", 3)[3] if base_url.count("/") > 2 else ""
        self._pages: dict[str, Page] = {}

    def paths(self, language: str = "") -> list[str]:
        """The address of every page, written the way build.py writes it, or only those in "en" or in "tr"."""
        files = (file.relative_to(self.folder).as_posix() for file in self.folder.rglob("*.html"))
        paths = sorted(file.removesuffix("index.html") for file in files)
        return [path for path in paths if not language or path.startswith("tr/") == (language == "tr")]

    def page(self, path: str = "") -> Page:
        if path not in self._pages:
            self._pages[path] = Page(self.file(path), path)
        return self._pages[path]

    def pages(self) -> list[Page]:
        return [self.page(path) for path in self.paths()]

    def file(self, path: str) -> Path:
        return self.folder / (path + "index.html" if path == "" or path.endswith("/") else path)
