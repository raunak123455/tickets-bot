"""Aggregates ticket-related news from Google News RSS, Nitter, and Reddit.

Twitter API v2 requires paid access, so we rely on Nitter mirrors and
Google News RSS as a free, no-auth alternative.  Reddit's public JSON
endpoint provides additional crowd-sourced signal.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger("rcb_bot.news")

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Public Nitter instances (these rotate; some may be down at any time)
_NITTER_INSTANCES = [
    "https://nitter.privacydev.net",
    "https://nitter.poast.org",
    "https://nitter.woodland.cafe",
]

_SUBREDDITS = ["ipl", "RCB", "Cricket"]


@dataclass
class NewsItem:
    """A single news / social-media result."""

    source: str
    title: str
    link: str
    snippet: str = ""
    timestamp: float = 0


class NewsMonitor:
    """Scans public news and social sources for RCB ticket chatter.

    Parameters
    ----------
    queries:
        Search phrases used across Google News, Nitter, and Reddit.
    hot_keywords:
        Lowercase phrases that suggest tickets are actually on sale.
    ca_bundle:
        Optional custom CA bundle path for TLS verification.
    """

    def __init__(
        self,
        queries: list[str],
        hot_keywords: list[str],
        ca_bundle: str = "",
    ) -> None:
        self.queries = queries
        self.hot_keywords = [kw.lower() for kw in hot_keywords]
        self.seen_titles: set[str] = set()
        self.client = httpx.Client(
            headers=_BROWSER_HEADERS,
            timeout=15,
            follow_redirects=True,
            verify=ca_bundle or True,
        )

    # -- relevance filters --------------------------------------------------

    @staticmethod
    def _is_relevant(text: str) -> bool:
        """Return *True* if *text* is about RCB **and** tickets."""
        low = text.lower()
        rcb = any(t in low for t in ("rcb", "royal challengers", "chinnaswamy", "bengaluru"))
        tix = any(t in low for t in ("ticket", "book", "sale", "live", "available", "buy"))
        return rcb and tix

    def _has_hot_signal(self, text: str) -> bool:
        low = text.lower()
        return any(kw in low for kw in self.hot_keywords)

    # -- source-specific checks --------------------------------------------

    def check_google_news(self) -> list[NewsItem]:
        """Fetch Google News RSS feeds for the first three queries."""
        items: list[NewsItem] = []
        for query in self.queries[:3]:
            try:
                url = (
                    f"https://news.google.com/rss/search"
                    f"?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
                )
                resp = self.client.get(url)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "xml")

                for entry in soup.find_all("item")[:10]:
                    title_tag = entry.find("title")
                    link_tag = entry.find("link")
                    if not title_tag or not link_tag:
                        continue
                    title_text = title_tag.get_text(strip=True)
                    link_text = (
                        link_tag.get_text(strip=True)
                        if link_tag.string
                        else str(link_tag.next_sibling or "").strip()
                    )
                    if title_text in self.seen_titles or not self._is_relevant(title_text):
                        continue
                    self.seen_titles.add(title_text)
                    items.append(NewsItem(
                        source="Google News",
                        title=title_text,
                        link=link_text,
                        timestamp=time.time(),
                    ))
                    logger.info("New article: %s", title_text)
            except Exception as exc:
                logger.error("Google News error for '%s': %s", query, exc)
        return items

    def check_nitter(self) -> list[NewsItem]:
        """Search Twitter via public Nitter instances."""
        items: list[NewsItem] = []
        for query in self.queries[:2]:
            for instance in _NITTER_INSTANCES:
                try:
                    search_url = f"{instance}/search?f=tweets&q={quote_plus(query)}"
                    resp = self.client.get(search_url, timeout=10)
                    if resp.status_code != 200:
                        continue
                    soup = BeautifulSoup(resp.text, "html.parser")
                    tweets = soup.select(".timeline-item .tweet-content, .tweet-body")
                    for tweet in tweets[:10]:
                        text = tweet.get_text(strip=True)
                        if text in self.seen_titles or not self._is_relevant(text):
                            continue
                        self.seen_titles.add(text)
                        items.append(NewsItem(
                            source="Twitter/X",
                            title=text[:200],
                            link=search_url,
                            snippet=text[:500],
                            timestamp=time.time(),
                        ))
                        logger.info("New tweet: %s", text[:100])
                    if tweets:
                        break
                except Exception as exc:
                    logger.debug("Nitter %s failed: %s", instance, exc)
        return items

    def check_reddit(self) -> list[NewsItem]:
        """Search Reddit JSON endpoints for ticket discussions."""
        items: list[NewsItem] = []
        for sub in _SUBREDDITS:
            try:
                url = (
                    f"https://www.reddit.com/r/{sub}/search.json"
                    f"?q=RCB+tickets&sort=new&t=day&restrict_sr=on"
                )
                resp = self.client.get(
                    url, headers={**_BROWSER_HEADERS, "Accept": "application/json"},
                )
                if resp.status_code != 200:
                    continue
                for post in resp.json().get("data", {}).get("children", [])[:5]:
                    pd = post.get("data", {})
                    title = pd.get("title", "")
                    link = f"https://reddit.com{pd.get('permalink', '')}"
                    if title in self.seen_titles or not self._is_relevant(title):
                        continue
                    self.seen_titles.add(title)
                    items.append(NewsItem(source="Reddit", title=title, link=link, timestamp=time.time()))
            except Exception as exc:
                logger.debug("Reddit r/%s error: %s", sub, exc)
        return items

    # -- aggregate ----------------------------------------------------------

    def check_all(self) -> list[NewsItem]:
        """Run all source checks and return combined results."""
        all_items: list[NewsItem] = []
        all_items.extend(self.check_google_news())
        all_items.extend(self.check_nitter())
        all_items.extend(self.check_reddit())

        hot = [i for i in all_items if self._has_hot_signal(f"{i.title} {i.snippet}")]
        if hot:
            logger.warning("HOT TICKET SIGNALS found in %d items!", len(hot))
        return all_items

    def close(self) -> None:
        self.client.close()
