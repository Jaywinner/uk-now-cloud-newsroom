import unittest

import trends


SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:ht="https://trends.google.com/trending/rss">
  <channel>
    <title>Daily Search Trends</title>
    <item>
      <title>tv licence fee</title>
      <ht:approx_traffic>2,000+</ht:approx_traffic>
      <pubDate>Fri, 18 Dec 2026 10:00:00 GMT</pubDate>
      <ht:news_item>
        <ht:news_item_title>TV licence fee cut for millions explained</ht:news_item_title>
        <ht:news_item_url>https://example.test/tv-licence</ht:news_item_url>
        <ht:news_item_source>BBC News</ht:news_item_source>
      </ht:news_item>
    </item>
    <item>
      <title>alabama vs cincinnati</title>
      <ht:approx_traffic>500+</ht:approx_traffic>
      <ht:news_item>
        <ht:news_item_title>Alabama prepares for the Gasparilla Bowl</ht:news_item_title>
        <ht:news_item_url>https://example.test/alabama</ht:news_item_url>
        <ht:news_item_source>Yahoo Sports</ht:news_item_source>
      </ht:news_item>
    </item>
  </channel>
</rss>
"""


class TrendParsingTests(unittest.TestCase):
    def test_parse_rss_keeps_news_and_traffic(self):
        trends_rows = trends.parse_trends_rss(SAMPLE_RSS)
        self.assertEqual(len(trends_rows), 2)
        self.assertEqual(trends_rows[0]["term"], "tv licence fee")
        self.assertEqual(trends_rows[0]["traffic_value"], 2000)
        self.assertEqual(trends_rows[0]["news"][0]["source"], "BBC News")

    def test_parse_traffic_units(self):
        self.assertEqual(trends.parse_traffic("200+"), 200)
        self.assertEqual(trends.parse_traffic("1.5K+"), 1500)
        self.assertEqual(trends.parse_traffic("2M+"), 2_000_000)

    def test_uk_relevance_skips_foreign_sport(self):
        rows = trends.parse_trends_rss(SAMPLE_RSS)
        self.assertTrue(trends.is_uk_relevant(rows[0]))
        self.assertFalse(trends.is_uk_relevant(rows[1]))

    def test_news_filter_skips_entertainment_and_foreign_sport(self):
        rows = trends.parse_trends_rss(SAMPLE_RSS)
        self.assertTrue(trends.is_news_trend(rows[0]))
        self.assertFalse(trends.is_news_trend(rows[1]))
        entertainment = {
            "term": "strictly final",
            "news": [
                {
                    "title": "Strictly Come Dancing confirms final songs",
                    "source": "Digital Spy",
                }
            ],
        }
        self.assertFalse(trends.is_news_trend(entertainment))
        foreign_bbc = {
            "term": "funeral",
            "news": [
                {
                    "title": "Chinese chef remembered at memorial in New York",
                    "source": "BBC",
                }
            ],
        }
        self.assertFalse(trends.is_uk_relevant(foreign_bbc))
        chart = {
            "term": "christmas number 1",
            "news": [
                {
                    "title": "Elton John breaks record for UK No 1",
                    "source": "The Guardian",
                }
            ],
        }
        self.assertFalse(trends.is_news_trend(chart))


class TrendMatchingTests(unittest.TestCase):
    def setUp(self):
        self.rows = trends.parse_trends_rss(SAMPLE_RSS)
        self.stories = [
            {
                "id": "story-1",
                "title": "TV licence fee cut for millions explained",
                "summary": "The government confirmed the licence fee change.",
            }
        ]

    def test_story_matches_trend_term(self):
        matches = trends.match_stories(self.stories, self.rows)
        self.assertEqual(matches[0]["story_id"], "story-1")
        self.assertIn("tv licence fee", matches[0]["trend_terms"])
        self.assertGreaterEqual(matches[0]["score"], 20)

    def test_brief_recommends_matched_term_and_hashtag(self):
        brief = trends.build_trend_brief(self.rows, self.stories)
        self.assertEqual(brief["status"], "ok")
        self.assertIn("tv licence fee", brief["recommended_search_terms"])
        self.assertIn("#TvLicenceFee", brief["recommended_hashtags"])
        self.assertEqual(len(brief["news_queries"]), 1)

    def test_brief_reports_unavailable_without_trends(self):
        brief = trends.build_trend_brief([], [])
        self.assertEqual(brief["status"], "unavailable")
        self.assertEqual(brief["recommended_search_terms"], [])

    def test_brief_uses_matched_x_trends_as_search_demand(self):
        x_trends = [
            {
                "term": "Al Carns",
                "traffic_value": 12000,
                "traffic": "12,000",
                "published_at": "2026-12-23T12:00:00+00:00",
                "news": [],
                "kind": "x_trend",
                "source": "X Trends UK",
            }
        ]
        stories = [
            {
                "id": "al-carns",
                "title": "Al Carns has war medals stolen",
                "summary": "The former defence minister reported the theft.",
            }
        ]
        brief = trends.build_trend_brief([], stories, x_trends=x_trends)
        self.assertEqual(brief["source"], "Google Trends RSS + X Trends UK")
        self.assertEqual(brief["x_trends_count"], 1)
        self.assertIn("Al Carns", brief["recommended_search_terms"])
        self.assertIn("#AlCarns", brief["recommended_hashtags"])

    def test_unmatched_x_trends_do_not_enter_search_terms(self):
        x_trends = [
            {
                "term": "NFL",
                "traffic_value": 90000,
                "news": [],
                "kind": "x_trend",
                "source": "X Trends UK",
            }
        ]
        brief = trends.build_trend_brief(
            [], [{"id": "story", "title": "NHS waiting lists fall", "summary": ""}],
            x_trends=x_trends,
        )
        self.assertNotIn("NFL", brief["recommended_search_terms"])


if __name__ == "__main__":
    unittest.main()
