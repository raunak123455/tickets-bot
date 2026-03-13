"""Tests for rcb_ticket_bot.web_monitor."""

from unittest.mock import MagicMock, patch

from rcb_ticket_bot.web_monitor import WebMonitor, WebMonitorResult


class TestWebMonitorParsing:
    def setup_method(self):
        self.monitor = WebMonitor(
            urls=["https://example.com"],
            hot_keywords=["book now", "tickets available", "buy now"],
        )

    def teardown_method(self):
        self.monitor.close()

    def test_extract_text_strips_scripts(self):
        html = "<html><body><h1>Hello</h1><script>var x=1;</script></body></html>"
        assert "hello" in self.monitor._extract_text(html)
        assert "var x" not in self.monitor._extract_text(html)

    def test_extract_title(self):
        html = "<html><head><title>RCB Tickets</title></head><body></body></html>"
        assert self.monitor._extract_title(html) == "RCB Tickets"

    def test_extract_title_missing(self):
        assert self.monitor._extract_title("<html><body></body></html>") == ""

    def test_content_hash_deterministic(self):
        assert self.monitor._content_hash("abc") == self.monitor._content_hash("abc")

    def test_content_hash_differs(self):
        assert self.monitor._content_hash("a") != self.monitor._content_hash("b")


class TestTicketSignals:
    def setup_method(self):
        self.monitor = WebMonitor(
            urls=["https://example.com"],
            hot_keywords=["book now", "tickets available", "buy now"],
        )

    def teardown_method(self):
        self.monitor.close()

    def test_positive_signal(self):
        assert "book now" in self.monitor._find_ticket_signals("hurry and book now!")

    def test_negative_signal(self):
        assert self.monitor._find_ticket_signals("just a regular page") == []

    def test_multiple_signals(self):
        text = "book now! tickets available. buy now!"
        signals = self.monitor._find_ticket_signals(text)
        assert len(signals) == 3


class TestCheckUrl:
    def setup_method(self):
        self.monitor = WebMonitor(
            urls=["https://example.com"],
            hot_keywords=["book now"],
        )

    def teardown_method(self):
        self.monitor.close()

    @patch("rcb_ticket_bot.web_monitor.httpx.Client.get")
    def test_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.text = "<html><head><title>Test</title></head><body>Hi</body></html>"
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        result = self.monitor.check_url("https://example.com")
        assert result.error is None
        assert result.page_title == "Test"
        assert not result.changed

    @patch("rcb_ticket_bot.web_monitor.httpx.Client.get")
    def test_detects_change(self, mock_get):
        r1 = MagicMock(text="<html><body>v1</body></html>")
        r1.raise_for_status = MagicMock()
        r2 = MagicMock(text="<html><body>v2 book now</body></html>")
        r2.raise_for_status = MagicMock()
        mock_get.side_effect = [r1, r2]

        self.monitor.check_url("https://example.com")
        result = self.monitor.check_url("https://example.com")
        assert result.changed
        assert "book now" in result.ticket_signals

    @patch("rcb_ticket_bot.web_monitor.httpx.Client.get")
    def test_error_tracking(self, mock_get):
        mock_get.side_effect = Exception("timeout")
        self.monitor.check_url("https://example.com")
        assert self.monitor.page_states["https://example.com"].consecutive_errors == 1

    @patch("rcb_ticket_bot.web_monitor.httpx.Client.get")
    def test_error_resets_on_success(self, mock_get):
        mock_get.side_effect = Exception("fail")
        self.monitor.check_url("https://example.com")

        mock_resp = MagicMock(text="<html><body>ok</body></html>")
        mock_resp.raise_for_status = MagicMock()
        mock_get.side_effect = None
        mock_get.return_value = mock_resp
        self.monitor.check_url("https://example.com")
        assert self.monitor.page_states["https://example.com"].consecutive_errors == 0


class TestWebMonitorResult:
    def test_defaults(self):
        r = WebMonitorResult(url="https://x.com", changed=False)
        assert r.error is None
        assert r.ticket_signals == []

    def test_with_signals(self):
        r = WebMonitorResult(url="https://x.com", changed=True, ticket_signals=["a", "b"])
        assert len(r.ticket_signals) == 2
