import json
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


SCRIPT = Path(__file__).resolve().parents[1] / "skills/product-research/scripts/research.py"


class ResearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = spec_from_file_location("research", SCRIPT)
        cls.runner = module_from_spec(spec)
        spec.loader.exec_module(cls.runner)

    def test_company_name_to_search_plan(self):
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "Field Notes", "--plan",
             "--domain", "fieldnotes.example", "--competitor", "Other Co"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["company"], "Field Notes")
        self.assertEqual(report["mode"], "plan")
        self.assertEqual(report["sources"], [])
        queries = "\n".join(item["query"] for item in report["queries"])
        for term in ("fieldnotes.example", "Other Co", "layoffs", "ramp.com",
                     "reddit.com", "g2.com", "capterra.com", "changelog", "funding"):
            self.assertIn(term, queries)

    def test_live_collection_skips_unverified_publisher_and_continues_after_failure(self):
        apps = {"results": [{"trackId": 12, "trackName": "Field Notes", "sellerName": "Other",
                             "sellerUrl": "https://fieldnotes.example.unrelated.example/"}]}
        story = {"objectID": "42", "title": "Trying Field Notes", "created_at": "2025-02-10"}
        responses = [json.dumps(apps), json.dumps({"hits": [story]}), b"unexpected HTML"]
        with patch.object(self.runner, "fetch", side_effect=responses) as requests:
            sources = self.runner.collect("Field Notes", "fieldnotes.example", [])
        self.assertEqual(requests.call_count, 3)
        self.assertEqual(sources[0]["results"][0]["match"], "name_candidate")
        self.assertEqual(sources[1]["status"], "unverified_listing")
        self.assertEqual(sources[2]["results"][0]["url"], "https://news.ycombinator.com/item?id=42")
        self.assertEqual(sources[3]["status"], "unavailable")

    def test_verified_app_reviews_group_fifty_unique_excerpts_and_omit_accounts(self):
        apps = {"results": [{"trackId": 12, "trackName": "Field Notes", "sellerName": "Notes",
                             "sellerUrl": "https://support.fieldnotes.example/"}]}
        review = {"title": {"label": "Works offline"}, "updated": {"label": "2025-02-10"},
                  "im:rating": {"label": "4"}, "author": {"name": "private handle"},
                  "content": {"label": "I love it. " * 20 + "The sync feature works offline."}}
        entries = [dict(review, id={"label": str(i+1)}) for i in range(50)]
        responses = [json.dumps(apps), json.dumps({"feed": {"entry": [entries[0], *entries]}}),
                     '{"hits":[]}', "<rss><channel/></rss>"]
        with patch.object(self.runner, "fetch", side_effect=responses) as requests:
            sources = self.runner.collect("Field Notes", "fieldnotes.example", [])
        self.assertIn("id=12", requests.call_args_list[1].args[0])
        self.assertEqual(sources[0]["results"][0]["match"], "seller_domain")
        self.assertEqual(len(sources[1]["results"]), 50)
        self.assertEqual(sources[1]["voice_summary"]["sample_size"], 50)
        self.assertIn("integration", sources[1]["voice_summary"]["review_tags"])
        self.assertEqual(sources[1]["results"][0]["id"], "1")
        self.assertLessEqual(len(sources[1]["results"][0]["excerpt"]), 180)
        self.assertNotIn("sync", sources[1]["results"][0]["excerpt"])
        self.assertNotIn("private handle", json.dumps(sources))
        self.assertEqual(sources[2]["status"], "no_matches")

    def test_brave_requires_key_and_stops_on_rate_limit(self):
        env = {k: v for k, v in os.environ.items() if k != "BRAVE_SEARCH_API_KEY"}
        run = subprocess.run([sys.executable, "-I", str(SCRIPT), "Example", "--brave"],
                             env=env, capture_output=True, text=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("--brave requires BRAVE_SEARCH_API_KEY", run.stderr)
        responses = ['{"results":[]}', '{"hits":[]}', "<rss><channel/></rss>",
                     HTTPError("https://api.search.brave.com/", 429, "rate limit", {}, None)]
        with patch.object(self.runner, "fetch", side_effect=responses) as requests:
            sources = self.runner.collect("Example", None, self.runner.search_plan("Example", None, []),
                                          "synthetic-test-token")
        self.assertEqual(requests.call_count, 4)
        self.assertEqual(sources[4]["error"], "HTTP 429")
        self.assertEqual(sources[-1]["status"], "skipped")
        self.assertNotIn("synthetic-test-token", json.dumps(sources))
        self.assertTrue(all(not request.args[1] for request in requests.call_args_list[:-1]))

    def test_multiple_publisher_products_require_verified_app_id(self):
        entry = {"trackName": "Notes", "sellerName": "Notes", "kind": "software",
                 "sellerUrl": "https://fieldnotes.example", "trackId": 12}
        apps = [entry, dict(entry, trackName="Clipper", trackId=13)]
        responses = [json.dumps({"results": apps}), '{"hits":[]}', "<rss><channel/></rss>"]
        with patch.object(self.runner, "fetch", side_effect=responses) as requests:
            sources = self.runner.collect("Notes", "fieldnotes.example", [])
        self.assertEqual(sources[1]["status"], "ambiguous_listing")
        self.assertEqual(requests.call_count, 3)
        responses = [json.dumps({"results": apps[1:]}), '{"feed":{"entry":[]}}',
                     '{"hits":[]}', "<rss><channel/></rss>"]
        with patch.object(self.runner, "fetch", side_effect=responses) as requests:
            sources = self.runner.collect("Notes", "fieldnotes.example", [], app_id="13")
        self.assertIn("/lookup?", requests.call_args_list[0].args[0])
        self.assertIn("id=13", requests.call_args_list[1].args[0])
        self.assertEqual(sources[1]["listing"], "https://apps.apple.com/us/app/id13")


if __name__ == "__main__":
    unittest.main()
