"""Core bot logic — orchestrates monitors, alerts, and the main loop."""

from __future__ import annotations

import logging
import signal
import time
from datetime import datetime
from typing import TYPE_CHECKING

from rcb_ticket_bot.alerts import AlertManager
from rcb_ticket_bot.browser import open_all_ticket_pages
from rcb_ticket_bot.news_monitor import NewsMonitor
from rcb_ticket_bot.web_monitor import WebMonitor

if TYPE_CHECKING:
    from rcb_ticket_bot.config import Config

logger = logging.getLogger("rcb_bot.main")


class RCBTicketBot:
    """Main monitoring bot that ties all components together.

    Lifecycle:

    1. **Warm-up** — the first cycle indexes existing content so that
       pre-existing keywords don't trigger false alerts.
    2. **Monitor loop** — checks websites every ``config.check_interval``
       seconds and news every ``config.twitter_check_interval`` seconds.
    3. **Alert** — any *new* ticket signal fires all configured channels.
    """

    def __init__(self, config: Config) -> None:
        self.config = config
        self.web_monitor = WebMonitor(
            config.ticket_urls, config.hot_keywords, ca_bundle=config.ca_bundle,
        )
        self.news_monitor = NewsMonitor(
            config.twitter_queries, config.hot_keywords, ca_bundle=config.ca_bundle,
        )
        self.alerts = AlertManager(config)

        self.running = True
        self.check_count = 0
        self.alerts_fired = 0
        self.start_time = time.time()
        self._warmed_up = False

        signal.signal(signal.SIGINT, self._shutdown)
        signal.signal(signal.SIGTERM, self._shutdown)

    # -- signal handler -----------------------------------------------------

    def _shutdown(self, _signum: int, _frame: object) -> None:
        logger.info("Shutting down gracefully...")
        self.running = False

    # -- status -------------------------------------------------------------

    def _log_status(self) -> None:
        elapsed = time.time() - self.start_time
        h, remainder = divmod(int(elapsed), 3600)
        m = remainder // 60
        logger.info(
            "Status: %d checks | %d alerts | Running for %dh %dm | Next in %ds",
            self.check_count, self.alerts_fired, h, m, self.config.check_interval,
        )

    # -- check routines -----------------------------------------------------

    def check_websites(self) -> None:
        for result in self.web_monitor.check_all():
            if result.error:
                continue
            if not self._warmed_up:
                if result.ticket_signals:
                    logger.info("Warm-up: ignoring initial signals on %s", result.url)
                continue
            if result.ticket_signals:
                self.alerts_fired += 1
                detail = (
                    f"TICKET SIGNALS DETECTED!\n\n"
                    f"URL: {result.url}\n"
                    f"Page Title: {result.page_title}\n"
                    f"Signals: {', '.join(result.ticket_signals)}\n"
                    f"Time: {datetime.now().strftime('%H:%M:%S')}"
                )
                self.alerts.send_ticket_alert(
                    source=f"Website ({result.url})", details=detail, urls=[result.url],
                )
                if self.config.auto_open_browser:
                    open_all_ticket_pages([result.url])
            elif result.changed:
                logger.warning("Page content changed: %s", result.url)
                self.alerts.send_info(
                    f"Page changed: {result.url}\nTitle: {result.page_title}\n"
                    "No ticket keywords yet — watching closely."
                )

    def check_news(self) -> None:
        items = self.news_monitor.check_all()
        if not self._warmed_up:
            logger.info("Warm-up: indexed %d existing articles (suppressing alerts)", len(items))
            return
        for item in items:
            is_hot = any(
                kw in f"{item.title} {item.snippet}".lower()
                for kw in self.config.hot_keywords
            )
            if is_hot:
                self.alerts_fired += 1
                self.alerts.send_ticket_alert(
                    source=f"News ({item.source})",
                    details=f"HOT SIGNAL: {item.title}",
                    urls=[item.link] if item.link else None,
                )
                if self.config.auto_open_browser:
                    open_all_ticket_pages()
            else:
                self.alerts.send_news_alert(title=item.title, source=item.source, link=item.link)

    # -- entry points -------------------------------------------------------

    def run_once(self) -> None:
        """Execute a single check cycle (useful for testing)."""
        self.check_count += 1
        logger.info("--- Check #%d at %s ---", self.check_count, datetime.now().strftime("%H:%M:%S"))
        self.check_websites()
        self.check_news()

    def run(self) -> None:
        """Start the main monitoring loop (blocks until interrupted)."""
        logger.info("Bot started! Monitoring for RCB tickets...")
        logger.info("Website interval: %ds | News interval: %ds", self.config.check_interval, self.config.twitter_check_interval)
        logger.info("Monitoring %d URLs | Auto-open browser: %s", len(self.config.ticket_urls), self.config.auto_open_browser)

        for w in self.config.validate():
            logger.warning(w)

        self.alerts.send_info(
            f"RCB Ticket Bot started at {datetime.now():%Y-%m-%d %H:%M:%S}\n"
            f"Monitoring {len(self.config.ticket_urls)} ticket pages."
        )

        # Warm-up: index existing content without triggering alerts
        logger.info("Running warm-up cycle (indexing existing content, no alerts)...")
        self.check_count += 1
        self.check_websites()
        self.check_news()
        self._warmed_up = True
        logger.info("Warm-up complete — alerts are now LIVE.")

        last_news_check = 0.0
        while self.running:
            try:
                self.check_count += 1
                now = time.time()
                logger.info("--- Check #%d at %s ---", self.check_count, datetime.now().strftime("%H:%M:%S"))
                self.check_websites()
                if (now - last_news_check) >= self.config.twitter_check_interval:
                    self.check_news()
                    last_news_check = now
                if self.check_count % 50 == 0:
                    self._log_status()
                time.sleep(self.config.check_interval)
            except KeyboardInterrupt:
                break
            except Exception as exc:
                logger.error("Unexpected error in main loop: %s", exc, exc_info=True)
                time.sleep(5)

        self._cleanup()

    def _cleanup(self) -> None:
        self.web_monitor.close()
        self.news_monitor.close()
        self._log_status()
        logger.info("Bot stopped.")
