#!/usr/bin/env python3
"""Find recurring charges (likely subscriptions) in a bank or card statement export.

Usage:
    python3 find_recurring.py statement.csv [more.csv ...] [--min 2]

Reads CSV exports from most banks and cards. Columns are found by header name:
  date:        date, posted, transaction date, posting date
  description: description, merchant, payee, name, details, memo
  amount:      amount, or debit / withdrawal (a separate credit column is ignored)
Dates in YYYY-MM-DD, MM/DD/YYYY, DD/MM/YYYY (guessed per file) or "Nov 3, 2026".

Groups charges by cleaned-up merchant name and keeps groups that repeat on a steady rhythm
(weekly, every 2 weeks, monthly, quarterly, every 6 months, yearly) with similar amounts.

Prints JSON: {"recurring": [{"name", "merchant", "amount", "currency": "", "cycle", "lastCharge",
  "nextRenewal", "charges", "priceHistory", "confidence"}], "rows": N, "skipped": N}
priceHistory lists each distinct amount with the date it first appeared, so a price hike shows up.
The output is a draft: show it to the user and let them confirm before anything is saved.
Only reads the files given; nothing is sent anywhere. Card numbers in descriptions are dropped.
"""
import calendar
import csv
import json
import re
import statistics
import sys
from datetime import date, datetime, timedelta

DATE_KEYS = ("transaction date", "date", "posted date", "posting date", "posted", "trans date")
DESC_KEYS = ("description", "merchant", "payee", "name", "details", "memo", "narrative", "transaction")
AMT_KEYS = ("amount", "debit", "withdrawal", "withdrawals", "debit amount", "amount (usd)")
CYCLES = [("weekly", 7, 1), ("biweekly", 14, 2), ("monthly", 30.4, 4), ("quarterly", 91, 7),
          ("semiannual", 182, 10), ("yearly", 365, 14)]
NOISE = re.compile(r"\b(pos|debit|purchase|card|recurring|payment|pmt|ach|online|www|com|inc|llc|ltd|"
                   r"autopay|subscription|bill|billing|help|us|usa|ca|ny|null|dd|so|dda)\b")
NOT_SUBS = re.compile(r"(transfer|xfer|zelle|venmo|atm|withdrawal|deposit|payroll|salary|interest|refund|"
                      r"credit card payment|autopay payment|thank you|cash back|fee reversal)", re.I)


def pick(headers, keys):
    low = {h.strip().lower(): h for h in headers if h}
    for k in keys:
        if k in low:
            return low[k]
    for k in keys:
        for h_low, h in low.items():
            if k in h_low:
                return h
    return None


def parse_amount(s):
    s = str(s or "").strip()
    if not s:
        return None
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-") or s.endswith("-")
    s = re.sub(r"[^0-9.,]", "", s)
    if s.count(",") and s.count(".") == 0 and re.search(r",\d{2}$", s):
        s = s.replace(".", "").replace(",", ".")  # 1.234,56 style
    s = s.replace(",", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def parse_date(s, dayfirst):
    s = str(s or "").strip()
    fmts = ["%Y-%m-%d", "%Y/%m/%d", "%b %d, %Y", "%d %b %Y", "%B %d, %Y", "%d-%b-%Y"]
    fmts[1:1] = ["%d/%m/%Y", "%d/%m/%y", "%m/%d/%Y", "%m/%d/%y"] if dayfirst else ["%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y", "%d/%m/%y"]
    for f in fmts:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def merchant(desc):
    d = str(desc or "").lower()
    d = re.sub(r"\b(sq|tst|pp|paypal|sp|dd|apl|google)\s*\*\s*", "", d)  # payment processor prefixes
    d = re.sub(r"[x*#]{2,}\d+|\d{4,}|\b\d+\b", " ", d)  # card tails, reference numbers
    d = re.sub(r"[^a-z& ]", " ", d)
    d = NOISE.sub(" ", d)
    words = d.split()
    return " ".join(words[:3])


def nice(m, sample):
    words = re.sub(r"[^A-Za-z& ]", " ", sample).split()
    keep = [w for w in words if w.lower() in m.split()]
    return " ".join(w.capitalize() if w.isupper() or w.islower() else w for w in keep[:3]) or m.title()


def read(path):
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    lines = text.splitlines()
    # Some banks put a few lines of account info before the header row.
    start = next((i for i, l in enumerate(lines[:15]) if re.search(r"date", l, re.I) and "," in l), 0)
    rows = list(csv.DictReader(lines[start:]))
    if not rows:
        return [], 0
    hd = rows[0].keys()
    dk, ek, ak = pick(hd, DATE_KEYS), pick(hd, DESC_KEYS), pick(hd, AMT_KEYS)
    if not (dk and ek and ak):
        raise SystemExit(f"{path}: could not find date, description and amount columns in {list(hd)}")
    raw_dates = [r.get(dk, "") for r in rows]
    dayfirst = any(re.match(r"\s*(1[3-9]|2\d|3[01])/", x or "") for x in raw_dates)
    out, skipped = [], 0
    for r in rows:
        d, a, desc = parse_date(r.get(dk), dayfirst), parse_amount(r.get(ak)), r.get(ek, "")
        if not d or a is None or a == 0 or NOT_SUBS.search(desc or ""):
            skipped += 1
            continue
        out.append({"date": d, "amount": a, "desc": desc})
    return out, skipped


def classify(gaps):
    med = statistics.median(gaps)
    for name, days, tol in CYCLES:
        if abs(med - days) <= tol:
            ok = sum(1 for g in gaps if abs(g - days) <= tol * 2)
            return name, days, ok / len(gaps)
    return None, None, 0


def main(argv):
    paths, min_n, it = [], 2, iter(argv)
    for a in it:
        if a == "--min":
            min_n = max(2, int(next(it, "2")))
        else:
            paths.append(a)
    if not paths:
        print(__doc__)
        return 1
    rows, skipped = [], 0
    for p in paths:
        r, s = read(p)
        rows += r
        skipped += s
    # Charges are whichever sign most rows have (banks differ); the other sign is refunds/credits.
    neg = sum(1 for r in rows if r["amount"] < 0)
    sign = -1 if neg >= len(rows) / 2 else 1
    groups = {}
    for r in rows:
        if r["amount"] * sign <= 0:
            continue
        m = merchant(r["desc"])
        if m:
            groups.setdefault(m, []).append({**r, "amount": round(abs(r["amount"]), 2)})

    # One biller, several subscriptions (Apple, Google, Amazon): split by price and look at each on its own.
    for m, ch in list(groups.items()):
        med = statistics.median(c["amount"] for c in ch)
        if len({c["date"] for c in ch}) >= min_n and sum(abs(c["amount"] - med) <= max(0.15 * med, 0.5) for c in ch) >= 0.6 * len(ch):
            continue
        prices = {}
        for c in ch:
            prices.setdefault(c["amount"], []).append(c)
        repeated = {a: g for a, g in prices.items() if len(g) >= 3}
        if repeated:
            del groups[m]
            for a, g in repeated.items():
                groups[f"{m} {a:.2f}"] = g

    found = []
    for m, ch in groups.items():
        ch.sort(key=lambda r: r["date"])
        # one charge per date (split authorisations) and drop wildly different amounts (one-off purchases)
        uniq = {}
        for c in ch:
            uniq.setdefault(c["date"], c)
        ch = list(uniq.values())
        if len(ch) < min_n:
            continue
        med_amt = statistics.median(c["amount"] for c in ch)
        steady = [c for c in ch if abs(c["amount"] - med_amt) <= max(0.15 * med_amt, 0.5)]
        if len(steady) < min_n or len(steady) < 0.6 * len(ch):  # mostly one-off purchases
            continue
        gaps = [(b["date"] - a["date"]).days for a, b in zip(steady, steady[1:])]
        if not gaps or min(gaps) == 0:
            continue
        cycle, days, fit = classify(gaps)
        if not cycle or fit < 0.6:
            continue
        last = steady[-1]
        hist, prev = [], None
        for c in steady:
            if c["amount"] != prev:
                hist.append({"d": c["date"].isoformat(), "amount": c["amount"]})
                prev = c["amount"]
        same_amt = steady[-1]["amount"] == steady[-2]["amount"]
        conf = "high" if len(steady) >= 3 and fit >= 0.8 and same_amt else "medium" if len(steady) >= 3 or same_amt else "low"
        nxt = last["date"] + timedelta(days=round(days)) if cycle in ("weekly", "biweekly") else None
        if nxt is None:
            months = {"monthly": 1, "quarterly": 3, "semiannual": 6, "yearly": 12}[cycle]
            y, mo = divmod(last["date"].month - 1 + months, 12)
            y, mo = last["date"].year + y, mo + 1
            nxt = date(y, mo, min(last["date"].day, calendar.monthrange(y, mo)[1]))
        name = nice(re.sub(r" [\d.]+$", "", m), last["desc"])
        found.append({"name": f"{name} ({last['amount']:.2f})" if m[-1].isdigit() else name, "merchant": m, "amount": last["amount"], "currency": "",
                      "cycle": cycle, "lastCharge": last["date"].isoformat(), "nextRenewal": nxt.isoformat(),
                      "charges": len(steady), "priceHistory": hist[-6:], "confidence": conf})
    found.sort(key=lambda f: ({"high": 0, "medium": 1, "low": 2}[f["confidence"]], -f["amount"]))
    print(json.dumps({"recurring": found, "rows": len(rows), "skipped": skipped}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
