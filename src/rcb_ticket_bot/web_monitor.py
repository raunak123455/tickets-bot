"""Polls ticket websites and detects content changes or booking keywords.

Each URL is hashed every cycle; a change in hash triggers a *page-changed*
event.  If the page text contains any of the configured *hot keywords*, a
*ticket-signal* event fires instead (higher severity).
"""

from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass, field

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger("rcb_bot.web")

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


@dataclass
class PageState:
    """Tracks per-URL monitoring state between check cycles."""

    url: str
    content_hash: str = ""
    last_checked: float = 0
    consecutive_errors: int = 0


@dataclass
class WebMonitorResult:
    """Outcome of a single URL check."""

    url: str
    changed: bool
    ticket_signals: list[str] = field(default_factory=list)
    page_title: str = ""
    error: str | None = None


class WebMonitor:
    """Periodically fetches ticket pages and looks for booking signals.

    Parameters
    ----------
    urls:
        List of ticket-page URLs to poll.
    hot_keywords:
        Lowercase phrases that indicate tickets are available.
    ca_bundle:
        Optional path to a custom CA certificate bundle (e.g. for
        corporate proxy environments).  Falls back to system defaults.
    """

    def __init__(
        self,
        urls: list[str],
        hot_keywords: list[str],
        ca_bundle: str = "",
    ) -> None:
        self.urls = urls
        self.hot_keywords = [kw.lower() for kw in hot_keywords]
        self.page_states: dict[str, PageState] = {
            url: PageState(url=url) for url in urls
        }
        self.client = httpx.Client(
            headers=_BROWSER_HEADERS,
            timeout=30,
            follow_redirects=True,
            verify=ca_bundle or True,
        )

    # -- internal helpers ---------------------------------------------------

    @staticmethod
    def _extract_text(html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "meta", "link", "noscript"]):
            tag.decompose()
        return soup.get_text(separator=" ", strip=True).lower()

    @staticmethod
    def _extract_title(html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        title_tag = soup.find("title")
        return title_tag.get_text(strip=True) if title_tag else ""

    @staticmethod
    def _content_hash(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    def _find_ticket_signals(self, text: str) -> list[str]:
        return [kw for kw in self.hot_keywords if kw in text]

    # -- public API ---------------------------------------------------------

    def check_url(self, url: str) -> WebMonitorResult:
        """Fetch *url* and compare to the last-known state."""
        state = self.page_states[url]
        try:
            resp = self.client.get(url)
            resp.raise_for_status()

            text = self._extract_text(resp.text)
            title = self._extract_title(resp.text)
            new_hash = self._content_hash(text)

            changed = state.content_hash != "" and state.content_hash != new_hash
            signals = self._find_ticket_signals(text)

            state.content_hash = new_hash
            state.last_checked = time.time()
            state.consecutive_errors = 0

            if changed:
                logger.info("Page changed: %s", url)
            if signals:
                logger.warning("TICKET SIGNALS on %s: %s", url, signals)

            return WebMonitorResult(
                url=url, changed=changed, ticket_signals=signals, page_title=title,
            )
        except Exception as exc:
            state.consecutive_errors += 1
            logger.error(
                "Error checking %s (attempt %d): %s",
                url, state.consecutive_errors, exc,
            )
            return WebMonitorResult(url=url, changed=False, error=str(exc))

    def check_all(self) -> list[WebMonitorResult]:
        """Run :meth:`check_url` for every configured URL."""
        return [self.check_url(url) for url in self.urls]

    def close(self) -> None:
        self.client.close()
