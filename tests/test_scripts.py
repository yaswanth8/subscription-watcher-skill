"""Tests for the subscription-watcher scripts. Run: python3 -m unittest discover -s tests -v"""
import json
import os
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


    def test_cost_per_use(self):
        r = self.report([{"name": "Gym", "amount": 50, "cycle": "monthly", "usesPerMonth": 2, "nextRenewal": "2026-12-01"},
                         {"name": "Spotify", "amount": 11.99, "cycle": "monthly", "usesPerMonth": 30, "nextRenewal": "2026-12-12"},
                         {"name": "Audible", "amount": 14.95, "cycle": "monthly", "usesPerMonth": 0, "nextRenewal": "2026-12-12"}])
        sug = {x["name"]: x for x in r["suggestions"]}
        self.assertEqual(next(x for x in r["subs"] if x["name"] == "Gym")["costPerUse"], 25.0)
        self.assertIn("$25.00 per use", sug["Gym"]["why"].replace("USD ", "$"))
        self.assertNotIn("Spotify", sug)
        self.assertEqual(sug["Audible"]["action"], "cancel")

    def test_shared_plan_and_yearly_switch(self):
        r = self.report([{"name": "Spotify Family", "amount": 19.99, "cycle": "monthly", "split": 4, "usage": "often", "nextRenewal": "2026-12-12"},
                         {"name": "Duolingo", "amount": 12.99, "cycle": "monthly", "annualPrice": 83.99, "usage": "often", "nextRenewal": "2026-12-02"}])
        self.assertEqual(r["totals"]["USD"]["monthly"], round(19.99 / 4 + 12.99, 2))
        sh = r["shared"][0]
        self.assertEqual((sh["yourShare"], sh["othersOwe"]), (5.0, 14.99))
        self.assertEqual(r["switch"][0]["saves"], 71.89)
        self.assertEqual([x["action"] for x in r["suggestions"] if x["name"] == "Duolingo"], ["switch"])

    def test_ics(self):
        with tempfile.TemporaryDirectory() as t:
            src = os.path.join(t, "s.json")
            with open(src, "w") as f:
                json.dump({"subs": [{"name": "Netflix", "amount": 17.99, "cycle": "monthly", "nextRenewal": "2026-12-03"},
                                    {"name": "Peacock", "amount": 7.99, "cycle": "monthly", "status": "trial", "trialEnds": "2026-11-30"}],
                           "settings": {"currency": "USD", "remindDays": 2}}, f)
            run("subs.py", src, "--today", "2026-11-26", "--ics", os.path.join(t, "x.ics"))
            with open(os.path.join(t, "x.ics")) as f:
                text = f.read()
        self.assertIn("RRULE:FREQ=MONTHLY", text)
        self.assertIn("SUMMARY:Peacock trial ends", text)
        self.assertIn("TRIGGER:-P2D", text)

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


class CancelAndOffers(unittest.TestCase):
    SUBS = [{"id": "sirius", "name": "SiriusXM", "amount": 24.99, "cycle": "monthly", "nextRenewal": "2026-12-20", "since": "2019-05-01",
             "priceHistory": [{"d": "2025-01-01", "amount": 21.99}, {"d": "2026-06-01", "amount": 24.99}],
             "competitor": {"name": "Spotify", "amount": 11.99}},
            {"id": "nyt", "name": "NYT", "amount": 25, "cycle": "monthly", "nextRenewal": "2026-12-28", "billedVia": "apple",
             "offer": {"amount": 4, "ends": "2027-01-05"}}]

    def path(self):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"subs": self.SUBS, "settings": {"currency": "USD"}}, f)
        f.close()
        return f.name

    def test_offer_counts_until_it_ends(self):
        r = json.loads(run("subs.py", self.path(), "--today", "2026-12-15"))
        nyt = next(s for s in r["subs"] if s["id"] == "nyt")
        self.assertEqual((nyt["monthly"], r["offers"][0]["ends"]), (4.0, "2027-01-05"))
        self.assertIn("offer-ends", [u["kind"] for u in r["upcoming"]])
        self.assertEqual(next(s for s in r["suggestions"] if s["id"] == "nyt")["action"], "decide")
        later = json.loads(run("subs.py", self.path(), "--today", "2027-01-10"))
        self.assertEqual(next(s for s in later["subs"] if s["id"] == "nyt")["monthly"], 25.0)

    def test_negotiate_kit(self):
        k = json.loads(run("subs.py", self.path(), "--cancel", "sirius", "--want", "lower", "--today", "2026-12-15"))
        self.assertEqual((k["want"], k["target"]), ("lower", 14.99))
        self.assertTrue(any("7 years" in x for x in k["leverage"]))
        self.assertIn("Spotify", k["scripts"]["lower"])
        self.assertIn("2026-12-20", k["scripts"]["cancel"])

    def test_cancel_kit_route(self):
        md = run("subs.py", self.path(), "--cancel", "nyt", "--md", "--today", "2026-12-15")
        self.assertIn("Billed by Apple", md)
        self.assertIn("Subject: Cancel my NYT subscription", md)


class Decide(unittest.TestCase):
    SUBS = [{"name": "Netflix", "amount": 18, "cycle": "monthly", "category": "streaming", "usage": "often", "nextRenewal": "2026-12-31"},
            {"name": "Hulu", "amount": 10, "cycle": "monthly", "category": "streaming"},
            {"name": "Max", "amount": 17, "cycle": "monthly", "category": "streaming"},
            {"name": "Spotify", "amount": 12, "cycle": "monthly", "category": "music", "annualPrice": 120, "split": 2},
            {"name": "Gym", "amount": 50, "cycle": "monthly", "status": "cancelled", "cancelledOn": "2026-06-15"},
            {"name": "News", "amount": 20, "cycle": "monthly", "status": "cancelled"},
            {"name": "Radio", "amount": 25, "cycle": "monthly", "offer": {"amount": 10, "start": "2026-06-15", "ends": "2027-06-15"}}]

    def go(self, *args):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"subs": self.SUBS, "settings": {"currency": "USD"}}, f)
        return run("subs.py", f.name, "--today", "2026-12-15", *args)

    def test_what_if(self):
        w = json.loads(self.go("--what-if", "hulu,Max,Disney", "--yearly", "spotify"))
        self.assertEqual(w["totals"]["USD"]["savesPerYear"], 324 + 12)
        self.assertEqual(w["unknown"], ["Disney"])

    def test_rotate(self):
        x = json.loads(self.go("--rotate", "streaming", "--keep", "netflix"))
        self.assertEqual((x["stay"], x["yearlyNow"], x["savesPerYear"]), (["Netflix"], 324.0, 162.0))
        self.assertEqual([m["name"] for m in x["schedule"][:3]], ["Hulu", "Max", "Hulu"])
        self.assertEqual(x["schedule"][0]["month"], "2027-01")
        self.assertIn("Needs two or more", self.go("--rotate", "music", "--md"))

    def test_saved(self):
        v = json.loads(self.go("--saved"))
        got = {x["name"]: x["saved"] for x in v["rows"]}
        self.assertAlmostEqual(got["Gym"], 300, delta=2)
        self.assertAlmostEqual(got["Radio"], 90, delta=1)
        self.assertEqual(v["undated"], ["News"])

    def test_calendar_keeps_end_of_month_renewals(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "r.ics")
            self.go("--ics", p)
            self.assertIn("BYMONTHDAY=28,29,30,31;BYSETPOS=-1", open(p).read())


if __name__ == "__main__":
    unittest.main()
