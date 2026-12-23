"""Check that source links work.

A link FAILS only when we can be sure it is wrong: the page is gone (404 or
410) or the website does not exist. Everything else is a warning, because many
news sites block automated checks.
"""

from __future__ import annotations

import http.client
import socket
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import quote, urlsplit, urlunsplit

TIMEOUT_SECONDS = 15
WORKERS = 8

# Two large, stable websites. If neither can be found, the problem is our own
# internet connection and not the link.
CONTROL_HOSTS = ("example.com", "github.com")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; SourceLinkCheck/1.0)",
    "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.8",
}

_BLOCKED = {
    401: "asks for a login (code 401)",
    403: "refused the automated check (code 403)",
    429: "said there were too many requests (code 429)",
}


@dataclass(frozen=True)
class LinkResult:
    url: str
    level: str  # "ok", "warning", or "error"
    message: str = ""


def _plain_ascii(url: str) -> str:
    """Convert letters such as g-breve so that the address can be sent."""
    parts = urlsplit(url)
    host = (parts.hostname or "").encode("idna").decode("ascii")
    if parts.port:
        host = f"{host}:{parts.port}"
    return urlunsplit((
        parts.scheme,
        host,
        quote(parts.path, safe="/%:@!$&'()*+,;=~-._"),
        quote(parts.query, safe="/%:@!$&'()*+,;=~-._?"),
        "",
    ))


def _internet_works() -> bool:
    for host in CONTROL_HOSTS:
        try:
            socket.getaddrinfo(host, 443)
            return True
        except OSError:
            continue
    return False


def _domain_is_missing(error: socket.gaierror) -> bool:
    missing = {
        getattr(socket, name)
        for name in ("EAI_NONAME", "EAI_NODATA")
        if hasattr(socket, name)
    }
    missing |= {11001, 11004}  # the same two answers on Windows
    return error.errno in missing


def _visit(url: str, timeout: float) -> LinkResult:
    request = urllib.request.Request(_plain_ascii(url), headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        start = urlsplit(url).path.strip("/")
        end = urlsplit(response.geturl()).path.strip("/")
    if start and not end:
        return LinkResult(
            url, "warning",
            "sends readers to the outlet's home page. The article may have been "
            "removed, or the address may be wrong. Open it to check",
        )
    return LinkResult(url, "ok")


def check_link(url: str, timeout: float = TIMEOUT_SECONDS) -> LinkResult:
    for attempt in (1, 2):
        try:
            return _visit(url, timeout)
        except urllib.error.HTTPError as error:
            error.close()
            if error.code in (404, 410):
                return LinkResult(
                    url, "error", f"leads to a page that does not exist (code {error.code})"
                )
            reason = _BLOCKED.get(error.code, f"answered with an error (code {error.code})")
            return LinkResult(url, "warning", f"could not be checked: the website {reason}")
        except (UnicodeError, ValueError, http.client.InvalidURL):
            return LinkResult(url, "error", "is not a usable web address")
        except (OSError, http.client.HTTPException) as error:
            cause = getattr(error, "reason", error)
            if isinstance(cause, TimeoutError):
                return LinkResult(
                    url, "warning", "could not be checked: the website took too long to answer"
                )
            if isinstance(cause, ssl.SSLError):
                return LinkResult(
                    url, "warning",
                    "could not be checked: the website has a security certificate problem",
                )
            if attempt == 1:
                time.sleep(1)  # one short pause, then one more try
                continue
            if isinstance(cause, socket.gaierror) and _domain_is_missing(cause):
                if _internet_works():
                    host = urlsplit(url).hostname
                    return LinkResult(url, "error", f"uses a website that does not exist ({host})")
                return LinkResult(
                    url, "warning", "could not be checked: there is no internet connection"
                )
            return LinkResult(url, "warning", "could not be checked: the connection failed")
    raise AssertionError("unreachable")


def check_links(urls: Iterable[str], timeout: float = TIMEOUT_SECONDS) -> dict[str, LinkResult]:
    """Check each different address once, several at a time."""
    unique = list(dict.fromkeys(urls))
    if not unique:
        return {}
    with ThreadPoolExecutor(max_workers=min(WORKERS, len(unique))) as pool:
        results = pool.map(lambda url: check_link(url, timeout), unique)
        return {result.url: result for result in results}
