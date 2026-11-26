"""Tests for the subscription-watcher scripts. Run: python3 -m unittest discover -s tests -v"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "subscription-watcher" / "scripts"
STATEMENT = ROOT / "evals" / "files" / "chase-statement.csv"


def run(script, *args):
    out = subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *map(str, args)],
                         capture_output=True, text=True, check=True).stdout
    return out


class Subs(unittest.TestCase):
    def report(self, subs, today="2026-11-26", days=30, settings=None):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"subs": subs, "settings": settings or {"currency": "USD"}}, f)
        return json.loads(run("subs.py", f.name, "--today", today, "--days", days))

    def test_totals_and_cycles(self):
        r = self.report([
            {"name": "A", "amount": 10, "cycle": "monthly", "nextRenewal": "2026-12-01"},
            {"name": "B", "amount": 120, "cycle": "yearly", "nextRenewal": "2027-06-01"},
            {"name": "C", "amount": 30, "cycle": "quarterly", "nextRenewal": "2027-01-01"},
            {"name": "D", "amount": 5, "cycle": "monthly", "status": "paused"},
        ])
        self.assertEqual(r["totals"]["USD"], {"monthly": 30.0, "yearly": 360.0, "count": 3})

    def test_rolls_past_dates_and_reports_charges(self):
        r = self.report([{"name": "Netflix", "amount": 17.99, "cycle": "monthly", "nextRenewal": "2026-10-03"}])
        self.assertEqual(r["subs"][0]["nextRenewal"], "2026-12-03")
        self.assertEqual(r["renewed"][0]["times"], 2)

    def test_month_end_anchor(self):
        r = self.report([{"name": "Max", "amount": 16.99, "cycle": "monthly", "start": "2026-01-31"}], today="2026-03-01")
        self.assertEqual(r["subs"][0]["nextRenewal"], "2026-03-31")

    def test_cancelling_becomes_cancelled(self):
        r = self.report([{"name": "X", "amount": 3, "cycle": "monthly", "nextRenewal": "2026-11-20", "status": "cancelling"}])
        self.assertEqual(r["subs"][0]["status"], "cancelled")
        self.assertIsNone(r["subs"][0]["nextRenewal"])
        self.assertNotIn("USD", r["totals"])

    def test_hike_overlap_and_suggestions(self):
        r = self.report([
            {"name": "Netflix", "amount": 17.99, "cycle": "monthly", "nextRenewal": "2026-12-03", "category": "streaming",
             "usage": "often", "priceHistory": [{"d": "2025-01-01", "amount": 15.49}, {"d": "2026-10-03", "amount": 17.99}]},
            {"name": "Hulu", "amount": 9.99, "cycle": "monthly", "nextRenewal": "2026-12-10", "category": "streaming", "usage": "rarely"},
            {"name": "Trial", "amount": 12.99, "cycle": "monthly", "status": "trial", "trialEnds": "2026-11-30", "nextRenewal": "2026-11-30"},
        ])
        self.assertEqual(r["hikes"][0]["pct"], 16.1)
        self.assertEqual(r["overlaps"][0]["names"], ["Netflix", "Hulu"])
        actions = {s["name"]: s["action"] for s in r["suggestions"]}
        self.assertEqual(actions["Hulu"], "cancel")
        self.assertEqual(actions["Trial"], "decide")
        self.assertEqual(actions["Netflix"], "review")
        self.assertEqual(r["upcoming"][0]["kind"], "trial-ends")

    def test_bad_rows_are_skipped(self):
        r = self.report([{"name": "Bad", "amount": "abc", "cycle": "monthly"}, {"name": "Odd", "amount": 1, "cycle": "sometimes"}])
        self.assertEqual(len(r["skipped"]), 2)

    def test_markdown(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump([{"name": "A", "amount": 10, "cycle": "monthly", "nextRenewal": "2026-12-01", "currency": "USD"}], f)
        md = run("subs.py", f.name, "--today", "2026-11-26", "--md")
        self.assertIn("USD 10.00/month", md)
        self.assertIn("| 2026-12-01 | A |", md)


class FindRecurring(unittest.TestCase):
    def test_statement(self):
        r = json.loads(run("find_recurring.py", STATEMENT))
        names = {x["merchant"]: x for x in r["recurring"]}
        self.assertEqual(set(names), {"netflix", "spotify", "apple", "planet fitness"})
        self.assertEqual(names["netflix"]["priceHistory"][-1], {"d": "2026-10-03", "amount": 17.99})
        self.assertEqual(names["spotify"]["nextRenewal"], "2026-12-12")

    def test_day_first_and_debit_column(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write("Date,Narrative,Debit,Credit\n03/11/2026,DD SKY DIGITAL,45.00,\n03/10/2026,DD SKY DIGITAL,45.00,\n"
                    "03/09/2026,DD SKY DIGITAL,45.00,\n15/10/2026,TESCO,12.30,\n")
        r = json.loads(run("find_recurring.py", f.name))
        self.assertEqual([x["name"] for x in r["recurring"]], ["Sky Digital"])
        self.assertEqual(r["recurring"][0]["nextRenewal"], "2026-12-03")


if __name__ == "__main__":
    unittest.main()
