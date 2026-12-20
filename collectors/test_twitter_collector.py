import importlib
import os
import unittest
from unittest.mock import Mock, patch

import requests

from collectors import config, twitter_collector as twitter


class SearchTests(unittest.TestCase):
    def configure(self, **values):
        with patch.dict(os.environ, values, clear=True), patch("dotenv.load_dotenv"):
            importlib.reload(config)
            importlib.reload(twitter)
        self.addCleanup(importlib.reload, twitter)
        self.addCleanup(importlib.reload, config)

    @patch("collectors.file_utils.save_json_atomic")
    @patch("requests.get")
    def test_keyword_pages(self, get, save):
        self.configure(TWITTER_PROVIDER="blipbird", TWITTERAPI_KEY="old", BLIPBIRD_API_KEY="new")
        get.return_value = Mock(status_code=200)
        get.return_value.json.side_effect = [
            {"tweets": [{"id": n, "author": {"userName": "writer"}}],
             "has_next_page": True, "next_cursor": "opaque"}
            for n in ("1", "2")
        ]
        posts = twitter.collect_twitter(["first", "second"])
        self.assertEqual(save.call_count, 2)
        self.assertEqual([p["author"] for p in posts], ["writer", "writer"])
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args.args[0], "https://api.blipbird.com/twitter/tweet/advanced_search")
        self.assertEqual(get.call_args.kwargs["headers"]["x-api-key"], "new")
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.assertEqual(get.call_args.kwargs["params"],
                         {"query": "first OR second", "queryType": "Latest", "cursor": "opaque"})

    @patch("requests.get")
    def test_no_legacy_fallback(self, get):
        self.configure(TWITTER_PROVIDER="blipbird", TWITTERAPI_KEY="old", OPENROUTER_API_KEY="other")
        config.validate_keys("openrouter")
        with self.assertRaises(SystemExit):
            twitter._search_page("demo")
        get.assert_not_called()

    @patch("requests.get")
    def test_legacy_gone_is_terminal(self, get):
        self.configure(TWITTERAPI_KEY="old", BLIPBIRD_API_KEY="unused")
        get.return_value = Mock(status_code=410)
        get.return_value.raise_for_status.side_effect = requests.HTTPError("Gone")
        with self.assertRaises(requests.HTTPError):
            twitter._search_page("demo")
        get.assert_called_once()
        self.assertEqual(get.call_args.kwargs["headers"]["x-api-key"], "old")
