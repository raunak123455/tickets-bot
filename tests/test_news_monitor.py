"""Tests for rcb_ticket_bot.news_monitor."""

from unittest.mock import MagicMock, patch

from rcb_ticket_bot.news_monitor import NewsItem, NewsMonitor


class TestRelevanceFilters:
    def setup_method(self):
        self.monitor = NewsMonitor(
            queries=["RCB tickets"],
            hot_keywords=["book now", "tickets live"],
        )

    def teardown_method(self):
        self.monitor.close()

    def test_relevant_positive(self):
        assert self.monitor._is_relevant("RCB ticket sale is live")
        assert self.monitor._is_relevant("Royal Challengers tickets available")
        assert self.monitor._is_relevant("Chinnaswamy stadium tickets booking")

    def test_relevant_negative(self):
        assert not self.monitor._is_relevant("RCB won the match yesterday")
        assert not self.monitor._is_relevant("Tickets for a movie")

    def test_hot_signal(self):
        assert self.monitor._has_hot_signal("Book now for the match")
        assert not self.monitor._has_hot_signal("Some random text")


class TestGoogleNewsParsing:
    def setup_method(self):
        self.monitor = NewsMonitor(
            queries=["RCB tickets"],
            hot_keywords=["book now"],
        )

    def teardown_method(self):
        self.monitor.close()

    @patch("rcb_ticket_bot.news_monitor.httpx.Client.get")
    def test_parses_rss(self, mock_get):
        rss = """\
<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title>RCB IPL Tickets Now Available for Chinnaswamy</title>
    <link>https://example.com/article1</link>
  </item>
  <item>
    <title>Unrelated weather article</title>
    <link>https://example.com/article2</link>
  </item>
</channel></rss>"""
        mock_resp = MagicMock(text=rss, status_code=200)
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        items = self.monitor.check_google_news()
        assert any("RCB" in i.title for i in items)
        assert all(i.source == "Google News" for i in items)

    @patch("rcb_ticket_bot.news_monitor.httpx.Client.get")
    def test_handles_error(self, mock_get):
        mock_get.side_effect = Exception("network error")
        assert self.monitor.check_google_news() == []


class TestDeduplication:
    def setup_method(self):
        self.monitor = NewsMonitor(queries=["q"], hot_keywords=["kw"])

    def teardown_method(self):
        self.monitor.close()

    def test_seen_titles_tracked(self):
        self.monitor.seen_titles.add("Already seen")
        assert "Already seen" in self.monitor.seen_titles


class TestNewsItem:
    def test_creation(self):
        item = NewsItem(source="Twitter", title="test", link="https://x.com")
        assert item.snippet == ""
        assert item.timestamp == 0

    def test_with_all_fields(self):
        item = NewsItem(source="Reddit", title="t", link="l", snippet="s", timestamp=1.0)
        assert item.timestamp == 1.0
