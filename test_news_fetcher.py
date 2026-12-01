import unittest
from datetime import datetime, timedelta, timezone
from threading import Barrier
from unittest.mock import patch

import requests

from news_fetcher import (
    candidate_distribution,
    fetch_news,
    normalize_article,
    normalize_gdelt_articles,
    parse_rss_entries,
    parse_timestamp,
    request_gdelt_once,
    select_candidate_pool,
)
from config import GLOBAL_NEWS_EDITIONS


class NewsFetcherTests(unittest.TestCase):
    # ----- start independent retrieval providers at the same time -----
    def test_fetch_news_overlaps_independent_provider_batches(self):
        provider_barrier = Barrier(3)

        # ----- wait until all retrieval providers have started -----
        def provider_batch(*args, **kwargs):
            provider_barrier.wait(timeout=3)
            return [], 1, 0

        # ----- wait until gdelt starts with the rss providers -----
        def gdelt_batch(*args, **kwargs):
            provider_barrier.wait(timeout=3)
            return [], 1, 0

        with (
            patch(
                "news_fetcher.fetch_provider_tasks",
                side_effect=provider_batch,
            ),
            patch(
                "news_fetcher.fetch_gdelt_articles",
                side_effect=gdelt_batch,
            ),
            patch("news_fetcher.resolve_google_news_links", return_value=0),
        ):
            articles = fetch_news("global", 1)

        self.assertEqual(articles, [])

    # ----- ensure global searches cover all requested macro regions -----
    def test_global_editions_cover_target_regions(self):
        coverage_regions = {
            edition["coverage_region"]
            for edition in GLOBAL_NEWS_EDITIONS
        }
        edition_names = {
            edition["name"] for edition in GLOBAL_NEWS_EDITIONS
        }

        self.assertEqual(
            coverage_regions,
            {
                "North America",
                "Europe",
                "East Asia",
                "Southeast Asia",
            },
        )
        self.assertTrue({
            "Japan",
            "China",
            "Taiwan",
            "South Korea",
            "Singapore",
            "Germany",
            "France",
        }.issubset(edition_names))

    # ----- verify timezone-aware provider date parsing -----
    def test_parse_timestamp_normalizes_supported_formats(self):
        self.assertEqual(
            parse_timestamp("2026-12-01T10:00:00+08:00"),
            datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            parse_timestamp("Tue, 01 Dec 2026 02:00:00 GMT"),
            datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            parse_timestamp("20261201T020000Z"),
            datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc),
        )
        self.assertIsNone(parse_timestamp("2026-12-01T02:00:00"))

    # ----- parse rss item fields and publisher attribution -----
    def test_parse_rss_entries_extracts_google_rss_fields(self):
        content = b"""<?xml version='1.0'?>
        <rss><channel><item>
          <title>Rates change - Example News</title>
          <link>https://news.google.com/rss/articles/example</link>
          <pubDate>Tue, 01 Dec 2026 02:00:00 GMT</pubDate>
          <source url='https://example.com'>Example News</source>
          <description>&lt;b&gt;Market update&lt;/b&gt;</description>
        </item></channel></rss>"""

        entries = parse_rss_entries(content)

        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["source"], "Example News")
        self.assertEqual(entries[0]["summary"], "Market update")
        self.assertEqual(
            parse_timestamp(entries[0]["published"]),
            datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc),
        )

    # ----- parse atom feeds and choose the alternate article link -----
    def test_parse_rss_entries_supports_atom_links(self):
        content = b"""<?xml version='1.0'?>
        <feed xmlns='http://www.w3.org/2005/Atom'>
          <entry>
            <title>Policy announcement</title>
            <link rel='self' href='https://example.com/feed/item'/>
            <link rel='alternate' href='https://example.com/story'/>
            <published>2026-12-01T02:00:00Z</published>
            <summary>Official update</summary>
          </entry>
        </feed>"""

        entries = parse_rss_entries(content)

        self.assertEqual(entries[0]["link"], "https://example.com/story")
        self.assertEqual(entries[0]["timestamp_type"], "published")

    # ----- reject articles outside the exact requested time range -----
    def test_normalize_article_enforces_utc_window(self):
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=1)
        timestamp = end - timedelta(days=1, seconds=1)

        article, reason = normalize_article(
            title="Old report",
            description="",
            content="",
            url="https://example.com/story",
            source="Example",
            timestamp_value=timestamp.isoformat(),
            start=start,
            end=end,
            provider="google_news_rss",
        )

        self.assertIsNone(article)
        self.assertEqual(reason, "out_of_window")

    # ----- keep gdelt observation timestamps clearly identified -----
    def test_gdelt_records_use_indexed_timestamp_metadata(self):
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=1)
        records = [{
            "title": "Central bank update",
            "url": "https://example.com/story",
            "domain": "example.com",
            "seendate": end.strftime("%Y%m%dT%H%M%SZ"),
        }]

        articles = normalize_gdelt_articles(records, start, end)

        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["timestamp_type"], "indexed_at")
        self.assertEqual(articles[0]["source_type"], "aggregator")

    # ----- keep gdelt calls at least five seconds apart -----
    def test_gdelt_request_observes_provider_interval(self):
        with (
            patch("news_fetcher.LAST_GDELT_REQUEST", 10.0),
            patch("news_fetcher.time.monotonic", return_value=10.0),
            patch("news_fetcher.time.sleep") as sleep,
            patch("news_fetcher.requests.get") as get,
        ):
            request_gdelt_once({"query": "inflation"})

        sleep.assert_called_once_with(5.0)
        get.assert_called_once()

    # ----- retain successful google results when other providers fail -----
    def test_fetch_news_keeps_results_when_providers_fail(self):
        end = datetime.now(timezone.utc)
        article = {
            "title": "Fresh market report",
            "description": "",
            "content": "",
            "url": "https://example.com/story",
            "source": "Example News",
            "published_at": end.isoformat(),
            "provider": "google_news_rss",
            "source_type": "news",
            "timestamp_type": "published",
        }

        with (
            patch("news_fetcher.fetch_google_news", return_value=[article]),
            patch("news_fetcher.resolve_google_news_links", return_value=0),
            patch(
                "news_fetcher.fetch_official_feed",
                side_effect=requests.ConnectionError("feed unavailable"),
            ),
            patch(
                "news_fetcher.request_gdelt",
                side_effect=requests.ConnectionError("gdelt unavailable"),
            ),
            patch("news_fetcher.logger.exception"),
        ):
            articles = fetch_news("global", 1)

        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["title"], "Fresh market report")

    # ----- merge duplicate stories discovered in separate editions -----
    def test_global_fetch_merges_edition_metadata_before_ranking(self):
        end = datetime.now(timezone.utc)
        editions = [
            {
                "name": "United States",
                "coverage_region": "North America",
                "locale": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
                "queries": ["macro news"],
            },
            {
                "name": "Japan",
                "coverage_region": "East Asia",
                "locale": {"hl": "ja-JP", "gl": "JP", "ceid": "JP:ja"},
                "queries": ["経済"],
            },
            {
                "name": "Germany",
                "coverage_region": "Europe",
                "locale": {"hl": "de-DE", "gl": "DE", "ceid": "DE:de"},
                "queries": ["Inflation"],
            },
        ]

        # ----- build mock records for each requested news edition -----
        def edition_results(region, query, start, end, **kwargs):
            edition = kwargs["edition_name"]
            region_name = kwargs["coverage_region"]
            if edition not in {"United States", "Japan", "Germany"}:
                return []

            is_duplicate = edition in {"United States", "Japan"}
            title = "Central bank changes policy" if is_duplicate else "German CPI rises"
            url = (
                "https://example.com/policy"
                if is_duplicate
                else "https://example.com/german-cpi"
            )
            return [{
                "title": title,
                "description": "Recent macroeconomic report",
                "content": "",
                "url": url,
                "source": "Example News",
                "published_at": end.isoformat(),
                "provider": "google_news_rss",
                "providers": ["google_news_rss"],
                "source_type": "news",
                "timestamp_type": "published",
                "discovery_regions": [region_name],
                "google_editions": [edition],
            }]

        with (
            patch("news_fetcher.GLOBAL_NEWS_EDITIONS", editions),
            patch(
                "news_fetcher.fetch_google_news",
                side_effect=edition_results,
            ),
            patch("news_fetcher.resolve_google_news_links", return_value=0),
            patch("news_fetcher.fetch_official_feed", return_value=[]),
            patch("news_fetcher.request_gdelt", return_value=[]),
        ):
            articles = fetch_news("global", 1)

        self.assertEqual(len(articles), 2)
        policy = next(
            article
            for article in articles
            if article["title"] == "Central bank changes policy"
        )
        self.assertEqual(
            set(policy["discovery_regions"]),
            {"North America", "East Asia"},
        )
        self.assertEqual(
            set(policy["google_editions"]),
            {"United States", "Japan"},
        )
        self.assertEqual(
            candidate_distribution(articles)[
                ("East Asia", "google_news_rss")
            ],
            1,
        )

    # ----- interleave candidate regions without constraining final ranks -----
    def test_candidate_pool_keeps_candidates_from_each_region(self):
        timestamp = datetime.now(timezone.utc).isoformat()
        articles = [
            {
                "title": f"North America story {index}",
                "published_at": timestamp,
                "discovery_regions": ["North America"],
                "provider": "google_news_rss",
            }
            for index in range(5)
        ]
        articles.extend([
            {
                "title": "East Asia macro story",
                "published_at": timestamp,
                "discovery_regions": ["East Asia"],
                "provider": "google_news_rss",
            },
            {
                "title": "Europe rates story",
                "published_at": timestamp,
                "discovery_regions": ["Europe"],
                "provider": "google_news_rss",
            },
        ])

        selected = select_candidate_pool(articles, 3)

        self.assertEqual(len(selected), 3)
        self.assertEqual(
            {article["discovery_regions"][0] for article in selected},
            {"North America", "East Asia", "Europe"},
        )


if __name__ == "__main__":
    unittest.main()
