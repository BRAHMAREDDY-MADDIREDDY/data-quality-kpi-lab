import copy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from quality import evaluate, load_scope, parse_amount, read_csv, reconcile, run, ROW_FIELDS

ROOT = Path(__file__).resolve().parents[1]
SCOPE = ROOT / "data/scope.csv"
RECORDS = ROOT / "data/records.csv"


class QualityTest(unittest.TestCase):
    def setUp(self):
        self.scope = load_scope(SCOPE)
        self.rows = list(read_csv(RECORDS, ROW_FIELDS))
        self.issues, self.metrics, self.summary = evaluate(self.scope, self.rows)

    def test_exact_counts(self):
        self.assertEqual(len(self.rows), 10)
        self.assertEqual(len(self.issues), 9)
        self.assertEqual(sum(r["rows_with_issues"] for r in self.summary), 6)
        self.assertEqual(len(self.metrics), 20)
        reconcile(self.issues, self.metrics, self.summary)

    def metric(self, source, month, rule):
        return next(r for r in self.metrics if (r["source"], r["month"], r["rule_id"]) == (source, month, rule))

    def test_duplicates_all_occurrences(self):
        r = self.metric("alpha", "2026-01", "unique_id")
        self.assertEqual((r["applicable_rows"], r["failed_rows"]), (4, 2))

    def test_duplicate_grain_scoped_by_month(self):
        r = self.metric("alpha", "2026-02", "unique_id")
        self.assertEqual(r["failed_rows"], 0)

    def test_consistency_applicable_denominator(self):
        r = self.metric("alpha", "2026-01", "status_amount")
        self.assertEqual((r["applicable_rows"], r["failed_rows"]), (3, 2))
        self.assertEqual(r["quality_rate"], .333333)

    def test_invalid_amount_excludes_consistency(self):
        r = self.metric("beta", "2026-01", "status_amount")
        self.assertEqual((r["applicable_rows"], r["failed_rows"]), (2, 0))

    def test_nonapplicable_rule(self):
        r = self.metric("alpha", "2026-02", "status_amount")
        self.assertEqual(r["applicable_rows"], 0)
        self.assertIsNone(r["quality_rate"])

    def test_empty_group(self):
        r = next(r for r in self.summary if r["source"] == "beta" and r["month"] == "2026-02")
        self.assertEqual(r["rows_total"], 0)
        self.assertIsNone(r["row_quality_rate"])
        self.assertIsNone(self.metric("beta", "2026-02", "required_fields")["quality_rate"])

    def test_missing_id_not_duplicate(self):
        r = self.metric("beta", "2026-01", "unique_id")
        self.assertEqual(r["applicable_rows"], 3)

    def test_nonfinite_amount(self):
        for value in ("NaN", "Infinity", "-1", "", "abc"):
            self.assertIsNone(parse_amount(value))

    def test_reconciliation_failure(self):
        incorrect = copy.deepcopy(self.metrics)
        incorrect[0]["failed_rows"] += 1
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            reconcile(self.issues, incorrect, self.summary)

    def test_scope_mismatch(self):
        bad = copy.deepcopy(self.rows)
        bad[0][1]["source"] = "unknown"
        with self.assertRaisesRegex(ValueError, "outside scope"):
            evaluate(self.scope, bad)

    def test_invalid_month(self):
        bad = copy.deepcopy(self.rows)
        bad[0][1]["month"] = "2026-13"
        with self.assertRaisesRegex(ValueError, "YYYY-MM"):
            evaluate(self.scope, bad)

    def test_cli_and_deterministic_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "one"
            second = Path(tmp) / "two"
            result = subprocess.run([sys.executable, str(ROOT/"quality.py"), "--output", str(out)],
                                    capture_output=True, check=True, text=True)
            self.assertIn("10 records", result.stdout)
            run(SCOPE, RECORDS, second)
            self.assertEqual(len(list(out.glob("*.csv"))), 6)
            for file in out.glob("*.csv"):
                self.assertEqual(file.read_bytes(), (second/file.name).read_bytes())


if __name__ == "__main__":
    unittest.main()
