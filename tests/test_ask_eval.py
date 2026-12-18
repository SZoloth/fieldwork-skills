"""Offline tests for the ask model-comparison eval. Run: python3 -I -m unittest discover -s tests"""
import contextlib, importlib.machinery, importlib.util, io, json, sys, unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
PATH = str(Path(__file__).resolve().parents[1] / "skills/ask/eval/compare.py")
loader = importlib.machinery.SourceFileLoader("ask_compare", PATH)
cmp = importlib.util.module_from_spec(importlib.util.spec_from_loader("ask_compare", loader))
loader.exec_module(cmp)


class Fixture(unittest.TestCase):
    def test_twenty_cases_and_golds_pass(self):
        cs = cmp.cases()
        self.assertEqual(len(cs), 20)
        self.assertEqual(len({c["id"] for c in cs}), 20)
        for c in cs:
            self.assertTrue(cmp.grade(c["check"], c["gold"]), c["id"])
            if "file" in c:
                self.assertIn(f"\n\nFILE: {c['file']}\n```\n", cmp.prompt_for(c))

    def test_grade_tolerates_wrapping_only(self):
        self.assertTrue(cmp.grade({"exact": "391"}, " `391`.\n"))
        self.assertFalse(cmp.grade({"exact": "391"}, "The answer is 391"))
        self.assertTrue(cmp.grade({"regex": r"^\$?10(\.0{1,2})?$"}, "$10.00"))


class Stats(unittest.TestCase):
    def test_wilson_and_sign(self):
        lo, hi = cmp.wilson(20, 20)
        self.assertAlmostEqual(lo, 0.839, places=3)
        self.assertEqual(hi, 1.0)
        self.assertEqual(cmp.sign_test(0, 0), 1.0)
        self.assertAlmostEqual(cmp.sign_test(0, 5), 0.0625)
        self.assertEqual(cmp.pct([1, 2, 3, 4], 0.5), 2.5)


class Run(unittest.TestCase):
    def test_main_paired_summary_with_fake_api(self):
        gold = {cmp.prompt_for(c): c["gold"] for c in cmp.cases()}

        def fake(req, timeout=None):
            body = json.loads(req.data)
            ans = gold[body["messages"][1]["content"]]
            if body["model"] == "cand":
                ans = "wrong"
            data = {"choices": [{"message": {"content": ans}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 10}}
            return contextlib.nullcontext(io.BytesIO(json.dumps(data).encode()))

        out = io.StringIO()
        with mock.patch.dict("os.environ", {"OPENAI_API_KEY": "x"}), \
                mock.patch("urllib.request.urlopen", fake), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = cmp.main(["--model", "cur@low", "--model", "cand@low", "--price", "cur=1,10"])
        s = json.loads(out.getvalue())
        self.assertEqual(rc, 0)
        self.assertEqual(s["cur@low"]["acc"], 1.0)
        self.assertEqual(s["cand@low"]["acc"], 0.0)
        self.assertEqual(s["cur@low"]["usd_per_1k"], 1.1)
        self.assertEqual(s["paired"]["current_only"], 20)


if __name__ == "__main__":
    unittest.main()
