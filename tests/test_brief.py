import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/product-research/scripts/brief.py"


def record():
    return {
        "company": "Fictional Co.", "question": "Who uses the café menu?",
        "sources": [{"id": "s1", "title": "Sample [menu]",
                     "url": "https://example.com/menu(2)?a=1&b=2", "observed": "2024-02-29"}],
        "findings": [{"kind": "Observation", "text": "The menu lists tea.", "sources": ["s1"]}],
        "next_test": "Ask a reader about [tea](https://example.com) and <b>coffee</b>.",
    }


class BriefTest(unittest.TestCase):
    def invoke(self, payload):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            path.write_bytes(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
            return subprocess.run([sys.executable, "-I", str(SCRIPT), str(path)], text=True,
                                  capture_output=True, check=False)

    def test_brief(self):
        result = self.invoke(record())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Who uses the café menu?", result.stdout)
        self.assertIn("**Observation** The menu lists tea. ([s1](<https://example.com/menu(2)?a=1&amp;b=2>))", result.stdout)
        self.assertIn(r"[Sample \[menu\]](<https://example.com/menu(2)?a=1&amp;b=2>)", result.stdout)
        self.assertIn(r"\[tea\]\(https&#58;//example.com\) and &lt;b&gt;coffee&lt;/b&gt;", result.stdout)

    def test_bad_records_fail_before_output(self):
        for key, value in [
            ("company", "A\nB"), ("next_test", ""), ("findings", []),
            ("findings", [{"kind": "Inference", "text": "Maybe.", "sources": ["missing"]}]),
            ("sources", record()["sources"] * 2),
            ("observed", "2025-02-29"), ("id", "x y"),
            ("url", "file:///tmp/menu"), ("url", "https://user@example.com/menu"),
            ("url", "https://127.0.0.1/menu"), ("url", "https://example.com:99999/"),
        ]:
            with self.subTest(key=key, value=value):
                data = record()
                target = data["sources"][0] if key in {"observed", "id", "url"} else data
                target[key] = value
                result = self.invoke(data)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("error:", result.stderr)

    def test_invalid_files(self):
        for payload in (b"{", b"\xff"):
            with self.subTest(payload=payload):
                result = self.invoke(payload)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
