"""Back-test: everyday cases the 1.3.0 release got wrong, plus the commands added in 1.4.0."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(os.environ.get("SKILL_ROOT") or Path(__file__).resolve().parent.parent)
SCRIPTS = ROOT / "subscription-watcher" / "scripts"


def run(script, *args, stdin=None, **files):
    """Run a script in a fresh folder holding `files` (name__ext=content); return its text."""
    with tempfile.TemporaryDirectory() as d:
        for name, content in files.items():
            text = content if isinstance(content, str) else json.dumps(content)
            (Path(d) / name.replace("__", ".")).write_text(text)
        r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], cwd=d, input=stdin,
                           capture_output=True, text=True)
        out = r.stdout + "".join(p.read_text() for p in Path(d).glob("*.ics"))
        return out if r.returncode in (0, 1) and out else out + r.stderr


def data(*args, **kw):
    return json.loads(run(*args, **kw))


def sub(name, amount, **kw):
    return {"id": name.lower(), "name": name, "amount": amount, "cycle": "monthly", "nextRenewal": "2027-01-10",
            "currency": "USD", "status": "active", **kw}


class Fixes(unittest.TestCase):
    def test_a_trial_that_converted_is_active(self):
        r = data("subs.py", "s.json", "--today", "2026-12-28", s__json={"subs": [
            sub("Peacock", 10, status="trial", trialEnds="2026-12-10", nextRenewal="2026-12-10")]})
        self.assertEqual(r["subs"][0]["status"], "active")

    def test_an_old_price_rise_is_not_news(self):
        s = sub("Netflix", 18, priceHistory=[{"d": "2023-01-01", "amount": 15}, {"d": "2024-01-01", "amount": 18}])
        self.assertNotIn("15.00", run("subs.py", "s.json", "--today", "2026-12-28", "--md", s__json={"subs": [s]}))

    def test_a_shared_plan_splits_the_discounted_price(self):
        s = sub("Spotify", 20, split=4, offer={"amount": 10, "ends": "2027-06-01"})
        self.assertIn("each other person owes USD 2.50", run("subs.py", "s.json", "--today", "2026-12-28", "--md", s__json={"subs": [s]}))

    def test_two_prices_from_one_biller_are_two_subscriptions(self):
        rows = "".join(f"{m}/12/2026,APPLE.COM/BILL,-2.99\n{m}/15/2026,APPLE.COM/BILL,-10.99\n" for m in (10, 11, 12))
        out = run("find_recurring.py", "st.csv", st__csv="Date,Description,Amount\n" + rows)
        self.assertIn("Apple (10.99)", out)
        self.assertIn("Apple (2.99)", out)


class Features(unittest.TestCase):
    SUBS = {"subs": [sub("Netflix", 18, usage="often"), sub("Hulu", 10, usage="never"), sub("Gym", 50, usage="rarely"),
                     sub("Prime", 139, usage="often", cycle="yearly", nextRenewal="2027-03-15")]}

    def test_fit_drops_the_unused_first_and_keeps_what_is_used(self):
        out = run("subs.py", "s.json", "--fit", 60, "--today", "2026-12-28", "--md", s__json=self.SUBS)
        self.assertIn("Gym", out)
        self.assertNotRegex(out, r"(?i)drop[^\n]*netflix")

    def test_forecast_puts_the_yearly_charge_in_its_month(self):
        out = run("subs.py", "s.json", "--forecast", "--today", "2026-12-28", "--md", s__json=self.SUBS)
        self.assertRegex(out, r"2027-03[^\n]*217")


if __name__ == "__main__":
    unittest.main()
