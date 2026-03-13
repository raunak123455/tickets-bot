"""Verifies hot-keyword detection against realistic ticket announcements."""

from rcb_ticket_bot.config import Config
from rcb_ticket_bot.web_monitor import WebMonitor


class TestKeywordCoverage:
    def setup_method(self):
        self.monitor = WebMonitor(["https://example.com"], Config().hot_keywords)

    def teardown_method(self):
        self.monitor.close()

    def test_bookmyshow_style(self):
        text = "book now for ipl 2026. rcb vs csk at chinnaswamy. limited seats available."
        assert len(self.monitor._find_ticket_signals(text)) > 0

    def test_rcb_official_style(self):
        text = "tickets available for all home matches. grab your tickets before they sell out."
        assert len(self.monitor._find_ticket_signals(text)) > 0

    def test_social_media_style(self):
        text = "rcb tickets just dropped! sale is live. go grab yours now!"
        assert len(self.monitor._find_ticket_signals(text)) > 0

    def test_false_positive_match_result(self):
        text = "rcb had a great win yesterday. virat kohli scored a century."
        assert self.monitor._find_ticket_signals(text) == []

    def test_false_positive_schedule(self):
        text = "what time does the match start tomorrow at chinnaswamy stadium"
        assert self.monitor._find_ticket_signals(text) == []
