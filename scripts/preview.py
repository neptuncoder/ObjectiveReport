"""See the site on your own computer before anything is published.

    python scripts/preview.py            show the site with the SAMPLE issues
    python scripts/preview.py --live     show exactly what would go live

Leave the window open while you look at the site. When you change a file, just
refresh the page. To stop, press Ctrl and C together.
"""

from __future__ import annotations

import argparse
import dataclasses
import html
import http.server
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import validate
from build import PREVIEW_FOLDER, BuildProblem, build_site
from common import ROOT, FileProblem, load_config

HOST = "127.0.0.1"  # only this computer can open the preview
WATCHED = ("config.yaml", "content", "data", "templates", "static", "scripts/schema.json")

TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
    ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2",
    ".xml": "application/xml; charset=utf-8", ".txt": "text/plain; charset=utf-8",
}

PROBLEM_PAGE = """<!DOCTYPE html>
<html lang="en-US"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>The preview needs a fix</title>
<style>:root{{color-scheme:light dark}}body{{max-width:48rem;margin:3rem auto;padding:0 1.25rem;font:1.0625rem/1.6 Georgia,serif}}
pre{{white-space:pre-wrap;font:0.9375rem/1.6 Consolas,monospace}}</style></head>
<body><h1>The preview needs a fix</h1>
<p>Fix the problem below, save the file, and refresh this page.</p><pre>{problem}</pre></body></html>"""


class Preview:
    """Rebuilds the site when a file has changed since the last build."""

    def __init__(self, root: Path, port: int, include_samples: bool):
        self.root, self.include_samples = root, include_samples
        self.origin = f"http://localhost:{port}"
        self.lock = threading.Lock()
        self.stamp: tuple | None = None
        self.problem = ""
        self.base_path = ""

    def _snapshot(self) -> tuple:
        files = []
        for name in WATCHED:
            path = self.root / name
            for item in sorted(path.rglob("*")) if path.is_dir() else [path]:
                if item.is_file():
                    details = item.stat()
                    files.append((str(item), details.st_mtime_ns, details.st_size))
        return tuple(files)

    def refresh(self) -> None:
        with self.lock:
            stamp = self._snapshot()
            if stamp == self.stamp:
                return
            self.stamp = stamp
            try:
                config = load_config(self.root)
                self.base_path = config.base_path
                local = dataclasses.replace(config, base_url=self.origin + config.base_path)
                build_site(self.root, PREVIEW_FOLDER, include_samples=self.include_samples, config=local)
                self.problem = ""
                print("Preview updated.")
            except (BuildProblem, FileProblem) as problem:
                self.problem = str(problem)
                print(self.problem)


class Handler(http.server.BaseHTTPRequestHandler):
    preview: Preview

    def do_GET(self) -> None:
        self._answer(send_body=True)

    def do_HEAD(self) -> None:
        self._answer(send_body=False)

    def _answer(self, send_body: bool) -> None:
        path = unquote(urlsplit(self.path).path)
        if "/static/" not in path:  # pages, the feed, and the sitemap must show the newest content
            self.preview.refresh()
            if self.preview.problem:
                page = PROBLEM_PAGE.format(problem=html.escape(self.preview.problem))
                return self._send(500, "text/html; charset=utf-8", page.encode("utf-8"), send_body)

        base = self.preview.base_path
        if path in ("", "/") and base:
            return self._redirect(base + "/")
        if base and path != base and not path.startswith(base + "/"):
            return self._not_found(send_body)

        folder = (self.preview.root / PREVIEW_FOLDER).resolve()
        try:
            target = (folder / path[len(base):].lstrip("/")).resolve()
        except (OSError, ValueError):  # the address cannot be a file name
            return self._not_found(send_body)
        if target != folder and folder not in target.parents:
            return self._not_found(send_body)
        if target.is_dir():
            if not path.endswith("/"):
                return self._redirect(path + "/")
            target /= "index.html"
        try:
            data = target.read_bytes()
        except OSError:
            return self._not_found(send_body)
        self._send(200, TYPES.get(target.suffix, "application/octet-stream"), data, send_body)

    def _not_found(self, send_body: bool) -> None:
        """Show the site's own 404 page, as GitHub Pages does."""
        page = self.preview.root / PREVIEW_FOLDER / "404.html"
        data = page.read_bytes() if page.is_file() else b"Page not found."
        self._send(404, "text/html; charset=utf-8", data, send_body)

    def _redirect(self, address: str) -> None:
        self.send_response(302)
        self.send_header("Location", "/" + address.lstrip("/"))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send(self, code: int, kind: str, data: bytes, send_body: bool) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if send_body:
            self.wfile.write(data)

    def log_message(self, *args) -> None:
        pass  # keep the window quiet


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # the usual 5 is too few: browsers ask for many files at once
    allow_reuse_address = False  # on Windows, reuse would let two previews share one port


def start_server(root: Path, port: int, include_samples: bool, tries: int = 20) -> Server:
    """Use the first free port, starting with the one asked for."""
    for number in range(port, port + tries):
        handler = type("PreviewHandler", (Handler,), {"preview": Preview(root, number, include_samples)})
        try:
            return Server((HOST, number), handler)
        except OSError:
            continue
    raise FileProblem(f"No free port was found between {port} and {port + tries - 1}. Close other previews and try again.")


def main() -> int:
    parser = argparse.ArgumentParser(description="See the site on your own computer.")
    parser.add_argument("--live", action="store_true", help="show exactly what would go live, without samples")
    parser.add_argument("--port", type=int, default=8000, help="the port to use (default: 8000)")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    options = parser.parse_args()

    validate.safe_console()
    try:
        server = start_server(ROOT, options.port, include_samples=not options.live)
    except FileProblem as problem:
        print(problem)
        return 1
    preview = server.RequestHandlerClass.preview
    preview.refresh()
    address = f"{preview.origin}{preview.base_path}/"
    print(f"\nOpen this address in your browser:  {address}")
    print("Keep this window open. To stop, press Ctrl and C together.\n", flush=True)
    if not options.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Preview stopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
