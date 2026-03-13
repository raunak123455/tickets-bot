"""CLI entry point — ``python -m rcb_ticket_bot``."""

from __future__ import annotations

import argparse
import logging
import sys
import time

from rcb_ticket_bot.alerts import AlertManager
from rcb_ticket_bot.bot import RCBTicketBot
from rcb_ticket_bot.browser import open_with_selenium
from rcb_ticket_bot.config import Config

BANNER = r"""
  ____   ____ ____    _____ _      _        _     ____        _
 |  _ \ / ___| __ )  |_   _(_) ___| | _____| |_  | __ )  ___ | |_
 | |_) | |   |  _ \    | | | |/ __| |/ / _ \ __| |  _ \ / _ \| __|
 |  _ <| |___| |_) |   | | | | (__|   <  __/ |_  | |_) | (_) | |_
 |_| \_\\____|____/    |_| |_|\___|_|\_\___|\__| |____/ \___/ \__|
                                                          v1.0.0
"""


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("rcb_bot.log", mode="a"),
        ],
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="rcb-ticket-bot",
        description="Real-time RCB IPL ticket monitor with multi-channel alerts.",
    )
    parser.add_argument("--test", action="store_true", help="Test all alert channels and exit")
    parser.add_argument("--once", action="store_true", help="Run one check cycle and exit")
    parser.add_argument("--selenium", action="store_true", help="Open BookMyShow with Selenium and wait")
    args = parser.parse_args()

    _setup_logging()
    logger = logging.getLogger("rcb_bot.main")
    config = Config()

    if args.test:
        print(BANNER)
        logger.info("Testing alert channels...")
        for line in AlertManager(config).test_alerts():
            logger.info(line)
        return

    if args.selenium:
        driver = open_with_selenium()
        if driver:
            logger.info("Selenium browser opened. Press Ctrl+C to quit.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                driver.quit()  # type: ignore[union-attr]
        return

    print(BANNER)
    bot = RCBTicketBot(config)
    if args.once:
        bot.run_once()
    else:
        bot.run()


if __name__ == "__main__":
    main()
