"""Tests for rcb_ticket_bot.config."""

from unittest.mock import patch

from rcb_ticket_bot.config import Config


class TestConfigDefaults:
    def test_default_intervals(self):
        c = Config()
        assert c.check_interval == 20
        assert c.twitter_check_interval == 60

    def test_default_ticket_urls(self):
        c = Config()
        assert len(c.ticket_urls) == 3
        assert any("bookmyshow" in u for u in c.ticket_urls)

    def test_hot_keywords_populated(self):
        c = Config()
        assert len(c.hot_keywords) > 10
        assert "book now" in c.hot_keywords
        assert "tickets live" in c.hot_keywords

    def test_queries_populated(self):
        c = Config()
        assert len(c.twitter_queries) >= 4

    @patch.dict("os.environ", {"EMAIL_RECEIVERS": "a@b.com,c@d.com,e@f.com"})
    def test_custom_email_receivers(self):
        c = Config()
        assert len(c.email_receivers) == 3


class TestConfigValidation:
    def test_warns_on_missing_telegram(self):
        c = Config()
        c.telegram_bot_token = ""
        warnings = c.validate()
        assert any("Telegram" in w for w in warnings)

    def test_warns_on_missing_email(self):
        c = Config()
        c.email_sender = ""
        warnings = c.validate()
        assert any("Email" in w for w in warnings)

    def test_warns_on_missing_ntfy(self):
        c = Config()
        c.ntfy_enabled = False
        warnings = c.validate()
        assert any("ntfy" in w for w in warnings)
