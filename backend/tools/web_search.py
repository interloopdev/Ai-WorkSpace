"""Web search + page fetch with SSRF protection. Kept separate from the LLM so providers can change."""
import ipaddress
import socket
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from backend.config import settings


def search(query: str, max_results: int | None = None) -> list[dict]:
    max_results = max_results or settings.max_search_results
    try:
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS
        raw = DDGS().text(query, max_results=max_results) or []
    except Exception:
        return []
    return [{"title": r.get("title", ""), "url": r.get("href") or r.get("url", ""), "snippet": r.get("body", "")}
            for r in raw if (r.get("href") or r.get("url"))]


def is_public_url(url: str) -> bool:
    """Block localhost / private network targets (SSRF)."""
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            return False
        for info in socket.getaddrinfo(p.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:
        return False


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg", "nav", "footer"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg", "nav", "footer") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def fetch_page(url: str, max_chars: int = 6000) -> dict:
    if not is_public_url(url):
        return {"url": url, "ok": False, "status": 0, "text": "", "error": "blocked: not a public http(s) URL"}
    try:
        r = httpx.get(url, timeout=12, follow_redirects=True, headers={"User-Agent": "NexusAI-Research/1.0"})
        if not is_public_url(str(r.url)):
            return {"url": url, "ok": False, "status": r.status_code, "text": "", "error": "blocked redirect"}
        if len(r.content) > 2_000_000:
            return {"url": url, "ok": False, "status": r.status_code, "text": "", "error": "page too large"}
        parser = _Text()
        parser.feed(r.text)
        text = " ".join(parser.parts)[:max_chars]
        return {"url": str(r.url), "ok": r.status_code == 200, "status": r.status_code, "text": text}
    except Exception as exc:
        return {"url": url, "ok": False, "status": 0, "text": "", "error": str(exc)[:120]}
