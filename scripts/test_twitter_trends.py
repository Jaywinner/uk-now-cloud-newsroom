import unittest

import twitter_trends


API_PAYLOAD = {
    "data": [
        {"trend_name": "Al Carns", "tweet_count": 12500},
        {"trend_name": "#Strictly", "tweet_count": 9000},
        {"trend_name": "Christmas", "tweet_count": 8000},
        {"trend_name": "Falklands", "tweet_count": 7000},
    ]
}

TRENDS24_PAGE = """
<ol class=trend-card__list>
  <li><span class=trend-name><a href="https://twitter.com/search?q=Al%20Carns" class=trend-link>Al Carns</a><span class=tweet-count data-count=12000>12K</span></span></li>
  <li><span class=trend-name><a href="https://twitter.com/search?q=Starlink" class=trend-link>Starlink</a><span class=tweet-count data-count=51000>51K</span></span></li>
  <li><span class=trend-name><a href="https://twitter.com/search?q=Falklands" class=trend-link>Falklands</a><span class=tweet-count data-count=70000>70K</span></span></li>
</ol>
"""


class TwitterTrendTests(unittest.TestCase):
    def test_parse_api_filters_entertainment_and_seasonal_noise(self):
        rows = twitter_trends.parse_twitter_api(API_PAYLOAD)
        terms = [row["term"] for row in rows]
        self.assertIn("Al Carns", terms)
        self.assertIn("Falklands", terms)
        self.assertNotIn("Strictly", terms)
        self.assertNotIn("Christmas", terms)

    def test_parse_trends24_reads_names_and_counts(self):
        rows = twitter_trends.parse_trends24(TRENDS24_PAGE)
        self.assertEqual(rows[0]["term"], "Falklands")
        self.assertEqual(rows[0]["traffic_value"], 70000)
        self.assertIn("Al Carns", [row["term"] for row in rows])
        self.assertNotIn("Strictly", [row["term"] for row in rows])

    def test_news_topic_filter_skips_entertainment_and_generic_trends(self):
        self.assertTrue(twitter_trends.is_x_news_topic("NHS waiting lists"))
        self.assertTrue(twitter_trends.is_x_news_topic("Yorkshire"))
        self.assertFalse(twitter_trends.is_x_news_topic("NFL"))
        self.assertFalse(twitter_trends.is_x_news_topic("Harry Potter"))

    def test_trend_rows_are_matchable_without_news_articles(self):
        rows = twitter_trends.parse_twitter_api(API_PAYLOAD)
        self.assertTrue(all(row["kind"] == "x_trend" for row in rows))
        self.assertTrue(all(row["news"] == [] for row in rows))


if __name__ == "__main__":
    unittest.main()
