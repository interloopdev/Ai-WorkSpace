"""Web search + page fetch with SSRF protection. Kept separate from the LLM so providers can change."""
import ipaddress
import os
import socket
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from backend.config import ROOT, settings


def _tavily_key() -> str:
    """TAVILY_API_KEY from the environment or from the .env file (no change to config.py needed)."""
    key = os.getenv("TAVILY_API_KEY", "")
    if not key:
        try:
            from dotenv import dotenv_values
            key = (dotenv_values(ROOT / ".env").get("TAVILY_API_KEY") or "").strip().strip('"\'')
        except Exception:
            key = ""
    return key


def _tavily(query: str, max_results: int, key: str) -> list[dict]:
    r = httpx.post("https://api.tavily.com/search", timeout=20,
                   headers={"Authorization": f"Bearer {key}"},
                   json={"query": query, "max_results": min(max_results, 10), "search_depth": "basic",
                         "include_answer": False})
    r.raise_for_status()
    return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": x.get("content", ""), "rich": True}
            for x in r.json().get("results", []) if x.get("url")]


def search(query: str, max_results: int | None = None) -> list[dict]:
    """Tavily (if TAVILY_API_KEY is set) -> DuckDuckGo fallback. Tavily results carry query-focused text ('rich')."""
    max_results = max_results or settings.max_search_results
    key = _tavily_key()
    if key:
        try:
            hits = _tavily(query, max_results, key)
            if hits:
                return hits
        except Exception:
            pass  # bad key / quota / network: fall back to DuckDuckGo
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
