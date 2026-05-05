"""Multi-channel alert system: Telegram, Email, Phone push, Desktop, Sound.

When a ticket-availability signal is detected the :class:`AlertManager`
fires **all** configured channels simultaneously in *bombardment mode*
(repeated messages) to maximise the chance of the user noticing.
"""

from __future__ import annotations

import contextlib
import logging
import platform
import smtplib
import subprocess
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from rcb_ticket_bot.config import Config

logger = logging.getLogger("rcb_bot.alerts")


# ---------------------------------------------------------------------------
# Phone push via ntfy.sh (free, no signup, no API key)
# ---------------------------------------------------------------------------
class PhonePushAlert:
    """Sends push notifications to phones via `ntfy.sh <https://ntfy.sh>`_."""

    def __init__(self, topic: str, enabled: bool = True, ca_bundle: str = "") -> None:
        self.topic = topic
        self.enabled = enabled and bool(topic)
        self.url = f"https://ntfy.sh/{topic}"
        self._verify: str | bool = ca_bundle or True

    def send(self, title: str, message: str, *, urgent: bool = False) -> bool:
        if not self.enabled:
            return False
        try:
            headers: dict[str, str] = {
                "Title": title[:256],
                "Priority": "urgent" if urgent else "high",
                "Tags": "rotating_light,ticket" if urgent else "cricket",
            }
            if urgent:
                headers["Actions"] = (
                    "view, Book on BookMyShow, "
                    "https://in.bookmyshow.com/explore/ipl-rcb-tickets, clear=true; "
                    "view, RCB Official, "
                    "https://shop.royalchallengers.com/ticket, clear=true"
                )
            resp = httpx.post(
                self.url, content=message.encode(),
                headers=headers, timeout=10, verify=self._verify,
            )
            resp.raise_for_status()
            logger.info("Phone push sent: %s", title)
            return True
        except Exception as exc:
            logger.error("Phone push failed: %s", exc)
            return False

    def bombard(self, title: str, message: str, times: int = 5, delay: float = 2.0) -> int:
        sent = 0
        for i in range(times):
            if self.send(f"[{i + 1}/{times}] {title}", message, urgent=True):
                sent += 1
            if i < times - 1:
                time.sleep(delay)
        return sent


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------
class TelegramAlert:
    """Sends messages via the Telegram Bot API."""

    def __init__(self, bot_token: str, chat_id: str, ca_bundle: str = "") -> None:
        self.enabled = bool(bot_token and chat_id)
        self._api = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self._chat_id = chat_id
        self._verify: str | bool = ca_bundle or True

    def send(self, message: str, *, urgent: bool = False) -> bool:
        if not self.enabled:
            return False
        try:
            prefix = "\U0001F6A8\U0001F6A8\U0001F6A8 TICKETS ALERT \U0001F6A8\U0001F6A8\U0001F6A8\n\n" if urgent else ""
            resp = httpx.post(
                self._api,
                json={"chat_id": self._chat_id, "text": prefix + message,
                      "parse_mode": "HTML", "disable_web_page_preview": False},
                timeout=10, verify=self._verify,
            )
            resp.raise_for_status()
            logger.info("Telegram alert sent")
            return True
        except Exception as exc:
            logger.error("Telegram send failed: %s", exc)
            return False

    def send_repeated(self, message: str, times: int = 5, delay: float = 2.0) -> int:
        sent = 0
        for i in range(times):
            if self.send(f"[{i + 1}/{times}] {message}", urgent=True):
                sent += 1
            if i < times - 1:
                time.sleep(delay)
        return sent


# ---------------------------------------------------------------------------
# Email (Gmail SMTP)
# ---------------------------------------------------------------------------
class EmailAlert:
    """Sends HTML+plain-text emails via Gmail SMTP-over-SSL."""

    def __init__(self, sender: str, password: str, receivers: list[str]) -> None:
        self.sender = sender
        self.password = password
        self.receivers = receivers
        self.enabled = bool(sender and password and receivers)

    def send(self, subject: str, body: str, *, urgent: bool = False) -> bool:
        if not self.enabled:
            return False
        try:
            msg = MIMEMultipart("alternative")
            msg["From"] = self.sender
            msg["To"] = ", ".join(self.receivers)
            if urgent:
                msg["X-Priority"] = "1"
                msg["Importance"] = "High"
                subject = f"[URGENT] {subject}"
            msg["Subject"] = subject

            html = self._build_html(body, urgent)
            msg.attach(MIMEText(body, "plain"))
            msg.attach(MIMEText(html, "html"))

            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(self.sender, self.password)
                server.sendmail(self.sender, self.receivers, msg.as_string())

            logger.info("Email sent to %d recipients: %s", len(self.receivers), subject)
            return True
        except Exception as exc:
            logger.error("Email send failed: %s", exc)
            return False

    def bombard(self, subject: str, body: str, times: int = 5, delay: float = 3.0) -> int:
        sent = 0
        for i in range(times):
            if self.send(f"{subject} [{i + 1}/{times}]", body, urgent=True):
                sent += 1
            if i < times - 1:
                time.sleep(delay)
        return sent

    @staticmethod
    def _build_html(body: str, urgent: bool) -> str:
        banner = "RCB TICKETS ARE LIVE!" if urgent else "RCB Ticket Update"
        return f"""\
<html><body>
<div style="background:#e63946;color:#fff;padding:20px;text-align:center;
            font-size:24px;font-weight:bold">{banner}</div>
<div style="padding:20px;font-family:Arial,sans-serif">
  {body.replace(chr(10), "<br>")}
  <br><br>
  <a href="https://in.bookmyshow.com/explore/ipl-rcb-tickets"
     style="display:inline-block;background:#e63946;color:#fff;padding:15px 30px;
            text-decoration:none;font-size:18px;border-radius:5px">
     BOOK NOW ON BOOKMYSHOW</a>
  <br><br>
  <a href="https://shop.royalchallengers.com/ticket"
     style="display:inline-block;background:#000;color:#cfab7a;padding:15px 30px;
            text-decoration:none;font-size:18px;border-radius:5px">
     RCB OFFICIAL TICKETS</a>
</div>
</body></html>"""


# ---------------------------------------------------------------------------
# Desktop (macOS-specific)
# ---------------------------------------------------------------------------
class DesktopAlert:
    """macOS-native notification centre alerts, alarm sounds, and TTS."""

    @staticmethod
    def notify(title: str, message: str, *, sound: bool = True) -> None:
        if platform.system() != "Darwin":
            return
        safe = lambda s, n: s.replace('"', '\\"').replace("'", "")[:n]  # noqa: E731
        snd = '-sound "Ping"' if sound else ""
        script = (
            f'display notification "{safe(message, 200)}" '
            f'with title "{safe(title, 100)}" subtitle "RCB Ticket Bot" {snd}'
        )
        with contextlib.suppress(Exception):
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)

    @staticmethod
    def alarm() -> None:
        if platform.system() != "Darwin":
            return
        for _ in range(10):
            subprocess.Popen(
                ["afplay", "/System/Library/Sounds/Glass.aiff"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(0.3)

    @staticmethod
    def say(text: str) -> None:
        if platform.system() != "Darwin":
            return
        subprocess.Popen(
            ["say", "-v", "Samantha", "-r", "200", text],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------
class AlertManager:
    """Fan-out alert dispatcher — fires every configured channel."""

    COOLDOWN_SECONDS = 60

    def __init__(self, config: Config) -> None:
        ca = config.ca_bundle
        self.telegram = TelegramAlert(config.telegram_bot_token, config.telegram_chat_id, ca)
        self.email = EmailAlert(config.email_sender, config.email_password, config.email_receivers)
        self.phone = PhonePushAlert(config.ntfy_topic, config.ntfy_enabled, ca)
        self.desktop = DesktopAlert()
        self._last_alert: float = 0

    def _should_alert(self) -> bool:
        return (time.time() - self._last_alert) > self.COOLDOWN_SECONDS

    def send_info(self, message: str) -> None:
        """Low-priority informational message (Telegram + phone only)."""
        self.telegram.send(message)
        self.phone.send("RCB Bot Info", message)

    def send_ticket_alert(
        self, source: str, details: str, urls: list[str] | None = None,
    ) -> None:
        """Full bombardment across every channel."""
        if not self._should_alert():
            logger.info("Alert cooldown active, skipping duplicate")
            return
        self._last_alert = time.time()

        url_text = "\n".join(urls or [])
        body = f"Source: {source}\n\n{details}\n\nURLs:\n{url_text}\n\nGO GO GO! Book immediately!"
        subject = "RCB TICKETS ARE LIVE - BOOK NOW!"

        logger.warning("FIRING ALL ALERTS — %s", source)
        self.desktop.notify("RCB TICKETS LIVE!", details[:100])
        self.desktop.alarm()
        self.desktop.say("R C B tickets are live! Book now! Hurry up!")
        self.phone.bombard("RCB TICKETS LIVE!", body, times=5, delay=2)
        self.telegram.send_repeated(body, times=5, delay=2)
        self.email.bombard(subject, body, times=5, delay=3)

    def send_news_alert(self, title: str, source: str, link: str) -> None:
        """Medium-priority alert for new relevant news."""
        msg = f"<b>New RCB Ticket News</b>\n\nSource: {source}\nTitle: {title}\nLink: {link}"
        self.telegram.send(msg)
        self.email.send(f"RCB Ticket News: {title[:80]}", f"{title}\n\nSource: {source}\nLink: {link}")
        self.phone.send("RCB Ticket News", f"{title}\n{link}")
        self.desktop.notify("RCB Ticket News", title[:100])

    def test_alerts(self) -> list[str]:
        """Send a test message on every channel and return status lines."""
        results: list[str] = []
        t = self.telegram.send("Test alert from RCB Ticket Bot — Telegram working!")
        results.append(f"Telegram: {'OK' if t else 'FAILED/DISABLED'}")
        e = self.email.send("RCB Bot Test", "If you got this, email alerts are working!")
        results.append(f"Email: {'OK' if e else 'FAILED/DISABLED'}")
        p = self.phone.send("RCB Bot Test", "Phone push working! Alerts will arrive here.")
        results.append(f"Phone Push (ntfy): {'OK' if p else 'FAILED/DISABLED'}")
        self.desktop.notify("RCB Bot Test", "Desktop notifications working!")
        results.append("Desktop: Sent (check notification centre)")
        self.desktop.alarm()
        results.append("Sound: Played alarm")
        return results
