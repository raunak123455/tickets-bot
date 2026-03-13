"""Tests for rcb_ticket_bot.alerts."""

import time
from unittest.mock import MagicMock, patch

from rcb_ticket_bot.alerts import (
    AlertManager,
    DesktopAlert,
    EmailAlert,
    PhonePushAlert,
    TelegramAlert,
)
from rcb_ticket_bot.config import Config


class TestPhonePushAlert:
    def test_disabled_without_topic(self):
        assert not PhonePushAlert("", enabled=True).enabled

    def test_disabled_with_flag(self):
        assert not PhonePushAlert("topic", enabled=False).enabled

    def test_enabled(self):
        p = PhonePushAlert("my-topic", enabled=True)
        assert p.enabled
        assert p.url == "https://ntfy.sh/my-topic"

    @patch("rcb_ticket_bot.alerts.httpx.post")
    def test_send_success(self, mock_post):
        mock_post.return_value = MagicMock(raise_for_status=MagicMock())
        assert PhonePushAlert("t", enabled=True).send("Title", "msg") is True

    @patch("rcb_ticket_bot.alerts.httpx.post")
    def test_urgent_headers(self, mock_post):
        mock_post.return_value = MagicMock(raise_for_status=MagicMock())
        PhonePushAlert("t", enabled=True).send("A", "B", urgent=True)
        headers = mock_post.call_args.kwargs.get("headers", {})
        assert headers["Priority"] == "urgent"
        assert "Actions" in headers


class TestTelegramAlert:
    def test_disabled_without_token(self):
        assert not TelegramAlert("", "123").enabled

    def test_disabled_without_chat_id(self):
        assert not TelegramAlert("token", "").enabled

    def test_send_disabled_returns_false(self):
        assert TelegramAlert("", "").send("msg") is False

    @patch("rcb_ticket_bot.alerts.httpx.post")
    def test_send_success(self, mock_post):
        mock_post.return_value = MagicMock(raise_for_status=MagicMock())
        assert TelegramAlert("tok", "123").send("msg") is True

    @patch("rcb_ticket_bot.alerts.httpx.post")
    def test_send_repeated(self, mock_post):
        mock_post.return_value = MagicMock(raise_for_status=MagicMock())
        assert TelegramAlert("tok", "123").send_repeated("m", times=3, delay=0.01) == 3
        assert mock_post.call_count == 3


class TestEmailAlert:
    def test_disabled_without_sender(self):
        assert not EmailAlert("", "pw", ["a@b.com"]).enabled

    def test_disabled_without_receivers(self):
        assert not EmailAlert("a@b.com", "pw", []).enabled

    def test_enabled(self):
        assert EmailAlert("a@b.com", "pw", ["c@d.com"]).enabled

    def test_send_disabled_returns_false(self):
        assert EmailAlert("", "", []).send("s", "b") is False

    @patch("rcb_ticket_bot.alerts.smtplib.SMTP_SSL")
    def test_send_success(self, mock_smtp):
        srv = MagicMock()
        mock_smtp.return_value.__enter__ = MagicMock(return_value=srv)
        mock_smtp.return_value.__exit__ = MagicMock(return_value=False)
        assert EmailAlert("s@g.com", "pw", ["r@g.com"]).send("Sub", "Body") is True
        srv.login.assert_called_once()
        srv.sendmail.assert_called_once()

    @patch("rcb_ticket_bot.alerts.smtplib.SMTP_SSL")
    def test_send_to_multiple_receivers(self, mock_smtp):
        srv = MagicMock()
        mock_smtp.return_value.__enter__ = MagicMock(return_value=srv)
        mock_smtp.return_value.__exit__ = MagicMock(return_value=False)
        receivers = ["a@b.com", "c@d.com"]
        EmailAlert("s@g.com", "pw", receivers).send("S", "B")
        assert srv.sendmail.call_args[0][1] == receivers

    @patch("rcb_ticket_bot.alerts.smtplib.SMTP_SSL")
    def test_urgent_headers(self, mock_smtp):
        srv = MagicMock()
        mock_smtp.return_value.__enter__ = MagicMock(return_value=srv)
        mock_smtp.return_value.__exit__ = MagicMock(return_value=False)
        EmailAlert("s@g.com", "pw", ["r@g.com"]).send("S", "B", urgent=True)
        raw = srv.sendmail.call_args[0][2]
        assert "[URGENT]" in raw
        assert "X-Priority: 1" in raw

    @patch("rcb_ticket_bot.alerts.smtplib.SMTP_SSL")
    def test_bombard(self, mock_smtp):
        srv = MagicMock()
        mock_smtp.return_value.__enter__ = MagicMock(return_value=srv)
        mock_smtp.return_value.__exit__ = MagicMock(return_value=False)
        assert EmailAlert("s@g.com", "pw", ["r@g.com"]).bombard("S", "B", times=3, delay=0.01) == 3


class TestDesktopAlert:
    @patch("rcb_ticket_bot.alerts.platform.system", return_value="Darwin")
    @patch("rcb_ticket_bot.alerts.subprocess.run")
    def test_notify_macos(self, mock_run, _):
        DesktopAlert.notify("Title", "Message")
        mock_run.assert_called_once()

    @patch("rcb_ticket_bot.alerts.platform.system", return_value="Linux")
    @patch("rcb_ticket_bot.alerts.subprocess.run")
    def test_notify_skipped_linux(self, mock_run, _):
        DesktopAlert.notify("Title", "Message")
        mock_run.assert_not_called()


class TestAlertManager:
    def _make_config(self) -> Config:
        c = Config()
        c.telegram_bot_token = "tok"
        c.telegram_chat_id = "123"
        c.email_sender = "s@g.com"
        c.email_password = "pw"
        c.email_receivers = ["r@g.com"]
        c.ntfy_topic = "test"
        c.ntfy_enabled = True
        return c

    def test_cooldown(self):
        mgr = AlertManager(self._make_config())
        assert mgr._should_alert()
        mgr._last_alert = time.time()
        assert not mgr._should_alert()
        mgr._last_alert = time.time() - 120
        assert mgr._should_alert()

    @patch.object(TelegramAlert, "send_repeated", return_value=5)
    @patch.object(EmailAlert, "bombard", return_value=5)
    @patch.object(PhonePushAlert, "bombard", return_value=5)
    @patch.object(DesktopAlert, "notify")
    @patch.object(DesktopAlert, "alarm")
    @patch.object(DesktopAlert, "say")
    def test_ticket_alert_fires_all(self, *_mocks):
        mgr = AlertManager(self._make_config())
        mgr.send_ticket_alert("Test", "Details", ["https://example.com"])
        for m in _mocks:
            m.assert_called_once()
