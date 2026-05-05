"""Opens ticket pages in the browser when tickets are detected.

Supports two modes:

1. **Standard** — uses :mod:`webbrowser` to open tabs (zero dependencies).
2. **Selenium** — launches a Chrome session with anti-detection flags,
   useful for staying in the queue and pre-filling details.
"""

from __future__ import annotations

import logging
import platform
import subprocess
import webbrowser

logger = logging.getLogger("rcb_bot.browser")

DEFAULT_TICKET_URLS = [
    "https://in.bookmyshow.com/explore/ipl-rcb-tickets",
    "https://shop.royalchallengers.com/ticket",
    "https://insider.in/search?q=rcb+chinnaswamy",
]


def open_all_ticket_pages(extra_urls: list[str] | None = None) -> None:
    """Open every ticket URL in new browser tabs."""
    urls = DEFAULT_TICKET_URLS + (extra_urls or [])
    logger.warning("Opening %d ticket pages in browser!", len(urls))
    for url in urls:
        try:
            webbrowser.open(url, new=2)
            logger.info("Opened: %s", url)
        except Exception:
            _fallback_open(url)


def _fallback_open(url: str) -> None:
    if platform.system() == "Darwin":
        try:
            subprocess.run(["open", url], check=True, timeout=5)
        except Exception as exc:
            logger.error("Fallback open failed for %s: %s", url, exc)


def open_with_selenium(url: str | None = None) -> object | None:
    """Launch Chrome via Selenium with anti-bot-detection flags.

    Returns the WebDriver instance (or *None* on failure).
    """
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager

        target = url or DEFAULT_TICKET_URLS[0]
        opts = Options()
        opts.add_argument("--start-maximized")
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        opts.add_experimental_option("useAutomationExtension", False)

        svc = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=svc, options=opts)
        driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"},
        )
        logger.warning("Selenium opening: %s", target)
        driver.get(target)
        return driver
    except ImportError:
        logger.warning("Selenium not installed — pip install selenium webdriver-manager")
        open_all_ticket_pages([url] if url else None)
        return None
    except Exception as exc:
        logger.error("Selenium failed: %s — falling back to standard browser", exc)
        open_all_ticket_pages([url] if url else None)
        return None
