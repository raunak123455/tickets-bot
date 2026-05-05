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
    
    def _check_district_match(self, state: PageState, html: str, url: str, text: str, title: str) -> WebMonitorResult:
        """Check District.in for specific match: CSK vs LSG on May 10."""
        soup = BeautifulSoup(html, "html.parser")
        
        # Strategy: Find the match title div directly, then find the button
        # The match title is in: <div style="white-space:pre-wrap">Chennai Super Kings vs Lucknow Super Giants</div>
        
        # Find all divs and look for the CSK vs LSG match title
        all_divs = soup.find_all('div')
        
        csk_lsg_match_found = False
        button_element = None
        
        for div in all_divs:
            div_text = div.get_text(strip=True)
            # Look for the exact match title
            if 'chennai super kings' in div_text.lower() and 'lucknow super giants' in div_text.lower():
                # Found the match title div!
                csk_lsg_match_found = True
                
                # Now navigate to find the button
                # The button is in a sibling/parent container
                parent = div.parent
                for _ in range(10):  # Look up to 10 levels
                    if parent is None:
                        break
                    
                    # Look for the button div with class "css-yp8hgb"
                    button_div = parent.find('div', class_='css-yp8hgb')
                    if button_div:
                        button_element = button_div.get_text(strip=True)
                        break
                    parent = parent.parent
                
                break
        
        if not csk_lsg_match_found:
            logger.info("CSK vs LSG match title not found on page")
            return WebMonitorResult(url=url, changed=False, page_title=title)
        
        # Now check the button state
        button_text = button_element.lower() if button_element else ""
        
        # Determine ticket status
        has_coming_soon = "coming soon" in button_text
        has_book_tickets = "book tickets" in button_text
        
        # Ticket is live if button says "Book tickets" (not "Coming soon")
        ticket_live = has_book_tickets and not has_coming_soon
        
        logger.info("CSK vs LSG button state: '%s' (live=%s)", button_text, ticket_live)
        
        # For first run (warm-up), just store the state
        if state.content_hash == "":
            state.content_hash = "book_button" if ticket_live else "coming_soon"
            state.last_checked = time.time()
            state.consecutive_errors = 0
            logger.info("Warm-up: CSK vs LSG match state = %s", 
                       "tickets LIVE!" if ticket_live else "coming soon")
            return WebMonitorResult(url=url, changed=False, page_title=title)
        
        # Compare current state with previous state
        previous_state = state.content_hash
        current_state = "book_button" if ticket_live else "coming_soon"
        
        changed = previous_state != current_state
        
        # Update state
        state.content_hash = current_state
        state.last_checked = time.time()
        state.consecutive_errors = 0
        
        if changed and ticket_live:
            logger.warning("TICKET LIVE: CSK vs LSG - Book tickets button activated!")
            return WebMonitorResult(
                url=url, 
                changed=True, 
                ticket_signals=["CSK vs LSG tickets live!"], 
                page_title=title,
            )
        elif changed:
            logger.info("CSK vs LSG match state changed: %s -> %s", previous_state, current_state)
        
        return WebMonitorResult(url=url, changed=changed, page_title=title)

    # -- public API ---------------------------------------------------------

    def check_url(self, url: str) -> WebMonitorResult:
        """Fetch *url* and compare to the last-known state."""
        state = self.page_states[url]
        try:
            resp = self.client.get(url)
            resp.raise_for_status()

            text = self._extract_text(resp.text)
            title = self._extract_title(resp.text)
            
            # For District.in, use targeted match detection instead of full page hash
            if "district.in" in url or "insider.in" in url:
                return self._check_district_match(state, resp.text, url, text, title)
            
            # For other sites, use hash comparison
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
