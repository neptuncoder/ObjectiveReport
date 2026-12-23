"""The link checker, tested against a small web server on this computer."""

from __future__ import annotations

import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import linkcheck
from conftest import errors, full_issue, warnings


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        page = self.path.strip("/")
        if page == "slow":
            time.sleep(1.5)
        if page.isdigit():
            self.send_response(int(page))
        elif page in ("moved", "moved-home"):
            self.send_response(301)
            self.send_header("Location", "/article" if page == "moved" else "/")
        else:
            self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


@pytest.mark.parametrize("page, level, words", [
    ("article", "ok", ""),
    ("moved", "ok", ""),
    ("404", "error", "page that does not exist"),
    ("410", "error", "page that does not exist"),
    ("401", "warning", "asks for a login"),
    ("403", "warning", "refused the automated check"),
    ("429", "warning", "too many requests"),
    ("500", "warning", "answered with an error (code 500)"),
    ("slow", "warning", "took too long"),
    ("moved-home", "warning", "home page"),
])
def test_answers(server, page, level, words):
    result = linkcheck.check_link(f"{server}/{page}", timeout=0.5)
    assert result.level == level and words in result.message


def _no_such_name(missing):
    real = socket.getaddrinfo

    def lookup(host, *args, **kwargs):
        if host in missing:
            raise socket.gaierror(socket.EAI_NONAME, "not found")
        if host in linkcheck.CONTROL_HOSTS:
            return []
        return real(host, *args, **kwargs)
    return lookup


def test_website_that_does_not_exist(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _no_such_name({"no-such-outlet.example"}))
    monkeypatch.setattr(linkcheck.time, "sleep", lambda seconds: None)
    result = linkcheck.check_link("https://no-such-outlet.example/story")
    assert result.level == "error" and "website that does not exist (no-such-outlet.example)" in result.message


def test_no_internet_is_not_blamed_on_the_link(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _no_such_name({"no-such-outlet.example", *linkcheck.CONTROL_HOSTS}))
    monkeypatch.setattr(linkcheck.time, "sleep", lambda seconds: None)
    result = linkcheck.check_link("https://no-such-outlet.example/story")
    assert result.level == "warning" and "no internet connection" in result.message


def test_letters_outside_english_are_sent_correctly():
    assert linkcheck._plain_ascii("https://b\u00fccher.example/a\u011f?q=\u0131#top") == \
        "https://xn--bcher-kva.example/a%C4%9F?q=%C4%B1"


def _issue_with_links(server, pages):
    issue = full_issue()
    for source, page in zip(issue["sources"], pages):
        source["url"] = f"{server}/{page}"
    return issue


def test_validator_reports_links_with_their_source(project, server, monkeypatch):
    monkeypatch.setattr("validate._is_web_address", lambda value: True)
    monkeypatch.setattr("validate.linkcheck.TIMEOUT_SECONDS", 2)
    project.add(_issue_with_links(server, ["404", "403", "article", "article"]))
    report = project.check(links="all")
    assert "Source s1 (Velmora Courier): the link leads to a page that does not exist" in errors(report)
    assert "Source s2 (Ostmere Ledger): the link could not be checked" in warnings(report)
    assert len(report.errors) == 1


def test_samples_are_never_link_checked(project, server):
    project.add_sample(_issue_with_links(server, ["404", "404", "404", "404"]))
    report = project.check(links="all")
    assert "does not exist" not in errors(report)


def test_only_new_or_changed_issues_are_visited(project, server):
    project.add(_issue_with_links(server, ["404", "404", "404", "404"]))
    project.publish()
    new = _issue_with_links(server, ["article", "403", "article", "article"])
    new["date"], new["forecast"]["id"] = "2027-01-08", "F-2027-01-08"
    project.add(new)
    report = project.check(links="changed", history=True)
    assert "page that does not exist" not in errors(report)
    assert "content/2027-01-08.json" in {finding.file for finding in report.warnings if "403" in finding.message}
