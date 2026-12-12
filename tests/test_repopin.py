import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, MagicMock

from benchmark.run import gold, measure
from repopin.__main__ import build, expand, main, render
from repopin.evidence import Ledger, validate_claims
from repopin.search import analyze, pack, rank, sources


class Retrieval(unittest.TestCase):
    def setUp(self):
        self.files = [("engine.py", "def calculate_total(price):\n    return price - 2"),
                      ("order.py", "from engine import calculate_total\nprint(calculate_total(5))")]

    def test_trace(self):
        rows = rank(analyze(self.files, 'File "C:\\code\\engine.py", line 2, in calculate_total'))
        self.assertEqual((rows[0]["path"], rows[0]["frame"]), ("engine.py", 2))
        self.assertIn("calculate_total", rows[0]["symbols"])
        self.assertEqual(rows[0]["via"], "order.py")

    def test_order_deterministic(self):
        q = "calculate_total"
        self.assertEqual(rank(analyze(self.files, q)), rank(analyze(reversed(self.files), q)))

    def test_budget(self):
        files = [("x.py", "subtotal = 25\n" * 100)]
        for budget in [256, 400, 800, 6000]:
            md = pack(rank(analyze(files, "subtotal"), budget=budget))
            self.assertGreater(len(md), 0)
            self.assertLessEqual(len(md), budget)

    def test_unknown(self):
        self.assertFalse(rank(analyze(self.files, "zznotpresent")))

    def test_parse_fallback(self):
        self.assertTrue(rank(analyze([("invalid.py", "def something(")], "something")))

    def test_html_escaping(self):
        injection = "</script><script>alert(1)</script>"
        self.assertNotIn(injection, render(build(self.files, "test", injection)))

    def test_ignored_git_files(self):
        import subprocess
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", tmp], check=True)
            (root / ".gitignore").write_text("excluded.py\n")
            for name in ["excluded.py", "public.py", ".secret.py", "script.txt"]:
                (root / name).write_text("pass")
            self.assertEqual(list(sources(root)), [("public.py", "pass")])

    def test_no_network(self):
        with patch("urllib.request.build_opener") as api:
            with TemporaryDirectory() as tmp:
                path = Path(tmp, "report.html")
                main(["demo/shop", "-f", "demo/issue.txt", "--html", str(path)])
                self.assertIn("payments.py", path.read_text(encoding="utf8"))
            api.assert_not_called()

    def test_api_mock(self):
        mock = MagicMock()
        obj = {"choices": [{"message": {"content": "coupon price amount"}}]}
        mock.open.return_value.__enter__.return_value.read.return_value = json.dumps(obj).encode()
        with patch("os.environ", dict(REPOPIN_BASE_URL="https://example.invalid/v1",
                   REPOPIN_API_KEY="dummy", REPOPIN_MODEL="test")), \
                patch("urllib.request.build_opener", return_value=mock):
            self.assertEqual(expand("优惠券"), "coupon price amount")
            self.assertNotIn("engine.py", str(mock.open.call_args.args[0].data))

    def test_hunks(self):
        expected = gold("--- a/a.py\n+++ b/a.py\n@@ -8,2 +8,2 @@\n body\n-old\n+new")
        self.assertEqual(expected, {"a.py": {9}})
        self.assertFalse(measure([dict(rank=1,path="a.py",start=1,end=5,markdown="")],
                                 expected)["span"])

    def test_bad_claims(self):
        for bad in [[], [None], [{"text": "guess", "evidence_ids": ["xyz"]}]]:
            with self.assertRaises(ValueError):
                validate_claims({"claims": bad}, {"known"})

    def test_stale(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp, "order.py")
            path.write_text("price = 3")
            ledger = Ledger(Path(tmp))
            sid = next(iter(ledger.locate("price")["evidence"]))
            claims = [{"text": "price equals 3", "evidence_ids": [sid]}]
            self.assertIn("order.py:L1", str(ledger.check(claims)))
            path.write_text("price = 4")
            with self.assertRaisesRegex(ValueError, "Stale"):
                ledger.check(claims)


if __name__ == "__main__":
    unittest.main()
