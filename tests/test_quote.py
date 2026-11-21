from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/product-research/scripts/check_quote.py"


class QuoteTest(unittest.TestCase):
    def test_excerpt_matches_whole_words_and_numbers(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "source.txt"
            source.write_text("The maintainers’\n  reports rose by 12%.", encoding="utf-8")
            for excerpt, status in [("the maintainers' reports", 0), ("12%", 0), ("2%", 1),
                                    ("report", 1), ("reports fell", 1), (" ", 2)]:
                with self.subTest(excerpt=excerpt):
                    run = subprocess.run([sys.executable, "-I", str(SCRIPT), str(source), excerpt],
                                         capture_output=True)
                    self.assertEqual(status, run.returncode)
