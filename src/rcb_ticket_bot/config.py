"""Application configuration loaded from environment variables.

All settings are read from a ``.env`` file (or the host environment).
Sensible defaults allow the bot to start with zero configuration, but
alert channels remain disabled until credentials are provided.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import certifi
from dotenv import load_dotenv

load_dotenv()

_PROJECT_DIR = Path(__file__).resolve().parent.parent.parent  # repo root


def _resolve_ca_bundle() -> str:
    """Return a TLS CA bundle path.

    Prefers ``CA_BUNDLE`` from the environment (useful on corporate networks
    with SSL-intercepting proxies), falling back to the ``certifi`` bundle.
    """
    env_ca = os.getenv("CA_BUNDLE", "")
    if env_ca:
        path = Path(env_ca)
        if not path.is_absolute():
            path = _PROJECT_DIR / path
        if path.exists():
            return str(path)
    return certifi.where()


def _split_csv(env_key: str, default: str = "") -> list[str]:
    """Split a comma-separated env var into a trimmed list."""
    raw = os.getenv(env_key, default)
    return [v.strip() for v in raw.split(",") if v.strip()]


@dataclass
class Config:
    """Central configuration object.

    Attributes are populated from environment variables at instantiation
    time.  Call :meth:`validate` to get a list of human-readable warnings
    about missing credentials.
    """

    # TLS -------------------------------------------------------------------
    ca_bundle: str = field(default_factory=_resolve_ca_bundle)

    # Telegram --------------------------------------------------------------
    telegram_bot_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    telegram_chat_id: str = field(default_factory=lambda: os.getenv("TELEGRAM_CHAT_ID", ""))

    # Email (Gmail SMTP) ----------------------------------------------------
    email_sender: str = field(default_factory=lambda: os.getenv("EMAIL_SENDER", ""))
    email_password: str = field(default_factory=lambda: os.getenv("EMAIL_PASSWORD", ""))
    email_receivers: list[str] = field(default_factory=lambda: _split_csv("EMAIL_RECEIVERS"))

    # Phone push via ntfy.sh ------------------------------------------------
    ntfy_topic: str = field(default_factory=lambda: os.getenv("NTFY_TOPIC", ""))
    ntfy_enabled: bool = field(
        default_factory=lambda: os.getenv("NTFY_ENABLED", "false").lower() == "true"
    )

    # Intervals (seconds) ---------------------------------------------------
    check_interval: int = field(
        default_factory=lambda: int(os.getenv("CHECK_INTERVAL_SECONDS", "20"))
    )
    twitter_check_interval: int = field(
        default_factory=lambda: int(os.getenv("TWITTER_CHECK_INTERVAL_SECONDS", "60"))
    )

    # Ticket page URLs ------------------------------------------------------
    ticket_urls: list[str] = field(default_factory=lambda: [
        u for u in [
            os.getenv("BOOKMYSHOW_URL", "https://in.bookmyshow.com/explore/ipl-rcb-tickets"),
            os.getenv("RCB_OFFICIAL_URL", "https://shop.royalchallengers.com/ticket"),
            os.getenv("PAYTM_INSIDER_URL", "https://www.district.in/events/ipl-ticket-booking"),
        ] if u
    ])

    # Search queries for news / social media --------------------------------
    twitter_queries: list[str] = field(default_factory=lambda: [
        "RCB tickets chinnaswamy",
        "RCB tickets sale live",
        "Royal Challengers Bangalore tickets",
        "RCB IPL tickets booking",
        "chinnaswamy stadium tickets IPL",
        "#RCBTickets",
    ])

    # Keywords that indicate tickets are live --------------------------------
    hot_keywords: list[str] = field(default_factory=lambda: [
        "book now", "buy now", "tickets available", "on sale", "grab your",
        "tickets live", "booking open", "hurry", "limited seats", "book tickets",
        "get your tickets", "sale is live", "tickets out", "just dropped",
        "go grab", "available now", "selling fast", "almost sold out",
    ])

    # Browser ---------------------------------------------------------------
    auto_open_browser: bool = field(
        default_factory=lambda: os.getenv("AUTO_OPEN_BROWSER", "true").lower() == "true"
    )

    # -- helpers ------------------------------------------------------------

    def validate(self) -> list[str]:
        """Return human-readable warnings for missing config values."""
        warnings: list[str] = []
        if not self.telegram_bot_token or not self.telegram_chat_id:
            warnings.append("Telegram credentials not set — Telegram alerts disabled")
        if not self.email_sender or not self.email_password:
            warnings.append("Email credentials not set — Email alerts disabled")
        if not self.email_receivers:
            warnings.append("No EMAIL_RECEIVERS set — Email alerts have no recipients")
        if not self.ntfy_enabled or not self.ntfy_topic:
            warnings.append("ntfy not configured — Phone push notifications disabled")
        return warnings
