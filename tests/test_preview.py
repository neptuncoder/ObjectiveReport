"""The local preview: it updates itself, explains mistakes, and stays on this computer."""

from __future__ import annotations

import http.client
import shutil
import socket
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

import preview
from conftest import ROOT, brief_issue

BASE = "/some-repo"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def start(project):
    """Start a preview of the temporary project. Stop it when the test ends."""
    for folder in ("templates", "static"):
        shutil.copytree(ROOT / folder, project.root / folder)
    servers = []

    def begin(include_samples: bool = True):
        server = preview.start_server(project.root, free_port(), include_samples)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        servers.append(server)

        def ask(path: str, method: str = "GET"):
            """Send the address exactly as written, without tidying it up first."""
            connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
            connection.request(method, path)
            answer = connection.getresponse()
            body = answer.read().decode("utf-8", errors="replace")
            connection.close()
            return answer.status, answer.headers, body
        return ask

    yield begin
    for server in servers:
        server.shutdown()
        server.server_close()


def test_pages_and_files(project, start):
    project.add_sample(brief_issue("2026-01-05"))
    ask = start()
    status, headers, _ = ask("/")
    assert status == 302 and headers["Location"] == f"{BASE}/"
    status, headers, body = ask(f"{BASE}/")
    assert status == 200 and headers["Content-Type"].startswith("text/html") and "A Quiet Day in Velmora" in body
    assert ask(f"{BASE}/issues/sample-2026-01-05/")[0] == 200
    assert ask(f"{BASE}/archive")[1]["Location"] == f"{BASE}/archive/"
    assert ask(f"{BASE}/tr")[1]["Location"] == f"{BASE}/tr/" and "A Quiet Day in Velmora" in ask(f"{BASE}/tr/")[2]
    assert ask(f"{BASE}/static/css/site.css")[1]["Content-Type"].startswith("text/css")
    assert ask(f"{BASE}/", "HEAD")[2] == ""
    assert ask(f"{BASE}/no-such-page/")[0] == 404


def test_the_live_option_hides_samples(project, start):
    project.add_sample(brief_issue("2026-01-05"))
    ask = start(include_samples=False)
    body = ask(f"{BASE}/")[2]
    assert "First issue coming soon" in body and "SAMPLE" not in body
    assert ask(f"{BASE}/issues/sample-2026-01-05/")[0] == 404


def test_changes_show_up_after_a_refresh(project, start):
    issue = brief_issue("2026-01-05")
    project.add(issue)
    ask = start()
    assert "A Quiet Day in Velmora" in ask(f"{BASE}/")[2]
    project.add({**issue, "headline": "A Loud Day in Ostmere"})
    assert "A Loud Day in Ostmere" in ask(f"{BASE}/")[2]
    project.add({**issue, "headline": "A Bright Day in Corvessa"})
    assert "A Bright Day in Corvessa" in ask(f"{BASE}/feed.xml")[2]


def test_a_mistake_is_explained_and_can_be_fixed(project, start):
    issue = brief_issue("2026-01-05")
    project.add({**issue, "headline": "<script>alert(1)</script>", "type": "long"})
    ask = start()
    status, _, body = ask(f"{BASE}/")
    assert status == 500 and "The preview needs a fix" in body and "2026-01-05.json" in body
    assert "<script>" not in body
    project.add(issue)
    assert ask(f"{BASE}/")[0] == 200


def test_many_requests_at_the_same_moment_are_all_answered(start):
    """A browser asks for many files at once. None may be dropped, or a page would lose its font or a button."""
    ask, together = start(), threading.Barrier(60)
    ask(f"{BASE}/")

    def one(_) -> int:
        together.wait(timeout=30)
        return ask(f"{BASE}/static/css/site.css")[0]

    with ThreadPoolExecutor(60) as people:
        assert list(people.map(one, range(60))) == [200] * 60


@pytest.mark.parametrize("address", [
    f"{BASE}/../config.yaml", f"{BASE}/%2e%2e/config.yaml", f"{BASE}/..%5cconfig.yaml", f"{BASE}/static/../../config.yaml",
    "/config.yaml", f"{BASE}//config.yaml", f"{BASE}/C:/Windows/win.ini", f"{BASE}/%00", f"{BASE}extra/",
])
def test_files_outside_the_site_cannot_be_opened(start, address):
    status, _, body = start()(address)
    assert status == 404 and "contact_email" not in body and "[fonts]" not in body


def test_only_this_computer_can_open_the_preview(project):
    server = preview.start_server(project.root, free_port(), True)
    try:
        assert server.server_address[0] == "127.0.0.1"
    finally:
        server.server_close()


def test_a_busy_port_is_skipped(project):
    first = preview.start_server(project.root, free_port(), True)
    second = preview.start_server(project.root, first.server_address[1], True)
    try:
        assert second.server_address[1] > first.server_address[1]
        assert second.RequestHandlerClass.preview.origin == f"http://localhost:{second.server_address[1]}"
    finally:
        first.server_close()
        second.server_close()
