import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/product-research/scripts/voices.py"


class VoiceTest(unittest.TestCase):
    def test_sample_is_deduplicated_and_traceable(self):
        post = {"channel":"reddit", "url":"https://example.org/thread", "excerpt":"I hate the expensive subscription."}
        review = {"channel":"review", "url":"https://example.org/review", "excerpt":"I love the sync feature."}
        run = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps([post, post, review]),
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["sample_size"], 2)
        self.assertEqual(result["discussion_themes"]["pricing"], [post["url"]])
        self.assertEqual(result["review_tags"]["integration"]["positive"], [review["url"]])
