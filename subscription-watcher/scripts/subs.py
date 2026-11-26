#!/usr/bin/env python3
"""Roll renewal dates forward and report what a subscription list costs and what needs attention.

Usage:
    python3 subs.py subs.json [--today YYYY-MM-DD] [--days 30] [--md]

subs.json is either a list of subscriptions or {"subs": [...], "settings": {...}}.
One subscription (only name, amount and cycle are required):
  {"id": "netflix", "name": "Netflix", "plan": "Standard", "amount": 17.99, "currency": "USD",
   "cycle": "monthly",                 # weekly | monthly | quarterly | yearly | "every 6 months"
   "nextRenewal": "2026-12-03",        # or "start": first charge date, and it is worked out
   "status": "active",                 # active | trial | paused | cancelling | cancelled
   "trialEnds": null,                  # for a trial, amount is the price once the trial ends "category": "streaming", "usage": "rarely",   # often | sometimes | rarely | never
   "priceHistory": [{"d": "2026-01-03", "amount": 15.49}, {"d": "2026-07-03", "amount": 17.99}],
   "cancelUrl": "https://...", "notes": ""}
settings (optional): {"currency": "USD", "remindDays": 3, "monthlyBudget": 120}

Prints JSON (or Markdown with --md):
  subs        every subscription with nextRenewal rolled past today and monthly/yearly cost added;
              save these back so the dashboard stays current
  renewed     subscriptions whose renewal date passed since it was last set (they have charged)
  upcoming    renewals and trial ends in the next --days days, soonest first
  hikes       the latest price is higher than the one before it
  overlaps    two or more active subscriptions in the same category
  suggestions what to cancel, decide on or review, with its yearlyCost (what cancelling would save)
  totals      per currency: monthly, yearly, count (no currency conversion is done)

Pure standard library, no network. Bad rows are reported under "skipped", never fatal.
"""
import calendar
import json
import re
import sys
from datetime import date, timedelta

LIVE = ("active", "trial")
PER_MONTH = {"weekly": 52 / 12, "biweekly": 26 / 12, "monthly": 1, "quarterly": 1 / 3,
             "semiannual": 1 / 6, "yearly": 1 / 12}
CYCLE_MONTHS = {"monthly": 1, "quarterly": 3, "semiannual": 6, "yearly": 12}
CYCLE_DAYS = {"weekly": 7, "biweekly": 14}
ALIASES = {"month": "monthly", "mo": "monthly", "annual": "yearly", "annually": "yearly", "year": "yearly",
           "yr": "yearly", "week": "weekly", "fortnightly": "biweekly", "every 2 weeks": "biweekly",
           "every 3 months": "quarterly", "every 6 months": "semiannual", "half-yearly": "semiannual",
           "every 12 months": "yearly", "every month": "monthly", "every year": "yearly"}


def cycle_of(raw):
    """Return (kind, n): ('days', 7) or ('months', 3). None if unknown."""
    c = str(raw or "monthly").strip().lower()
    c = ALIASES.get(c, c)
    if c in CYCLE_DAYS:
        return ("days", CYCLE_DAYS[c])
    if c in CYCLE_MONTHS:
        return ("months", CYCLE_MONTHS[c])
    m = re.fullmatch(r"every (\d+) (day|week|month|year)s?", c)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        return {"day": ("days", n), "week": ("days", 7 * n), "month": ("months", n), "year": ("months", 12 * n)}[unit]
    return None


def per_month(kind, n):
    return 365.25 / 12 / n if kind == "days" else 1 / n


def add_months(d, months, anchor_day):
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(anchor_day, calendar.monthrange(y, m)[1]))


def step(d, kind, n, anchor):
    return d + timedelta(days=n) if kind == "days" else add_months(d, n, anchor)


def parse_date(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def money(cur, v):
    return f"{cur} {v:,.2f}".strip()


def norm_name(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def build(data, today, days):
    rows = data.get("subs") if isinstance(data, dict) else data
    settings = data.get("settings", {}) if isinstance(data, dict) else {}
    default_cur = settings.get("currency") or ""
    out = {"today": today.isoformat(), "subs": [], "renewed": [], "upcoming": [], "hikes": [],
           "overlaps": [], "suggestions": [], "totals": {}, "skipped": []}
    horizon = today + timedelta(days=days)

    for raw in rows or []:
        s = dict(raw)
        name = s.get("name")
        cyc = cycle_of(s.get("cycle"))
        try:
            amount = round(float(s.get("amount")), 2)
        except (TypeError, ValueError):
            amount = None
        if not name or amount is None or cyc is None:
            out["skipped"].append({"name": name, "why": "needs name, a numeric amount and a known cycle"})
            continue
        kind, n = cyc
        s["amount"], s["currency"] = amount, s.get("currency") or default_cur
        s["status"] = s.get("status") or "active"
        s["id"] = s.get("id") or (norm_name(name)[:40] or "sub")
        nxt = parse_date(s.get("nextRenewal")) or parse_date(s.get("start"))
        if nxt:
            anchor = int(s.get("billingDay") or nxt.day)
            if kind == "months":
                s["billingDay"] = anchor
            charged = []
            while nxt <= today and s["status"] in LIVE + ("cancelling",):
                charged.append(nxt)
                nxt = step(nxt, kind, n, anchor)
            if charged and s["status"] == "cancelling":
                s["status"] = "cancelled"  # the cancellation took effect at the end of the paid period
                s["cancelledOn"] = charged[0].isoformat()
                nxt = None
            elif charged and parse_date(raw.get("nextRenewal")):
                out["renewed"].append({"id": s["id"], "name": name, "on": charged[-1].isoformat(),
                                       "amount": amount, "currency": s["currency"], "times": len(charged)})
            s["nextRenewal"] = nxt.isoformat() if nxt else None
        pm = amount * per_month(kind, n)
        s["monthly"], s["yearly"] = round(pm, 2), round(pm * 12, 2)
        out["subs"].append(s)

        live = s["status"] in LIVE
        if live:
            t = out["totals"].setdefault(s["currency"], {"monthly": 0.0, "yearly": 0.0, "count": 0})
            t["monthly"] += pm
            t["yearly"] += pm * 12
            t["count"] += 1

        trial_end = parse_date(s.get("trialEnds"))
        if s["status"] == "trial" and trial_end and today <= trial_end <= horizon:
            out["upcoming"].append({"id": s["id"], "name": name, "date": trial_end.isoformat(), "kind": "trial-ends",
                                    "in": (trial_end - today).days, "amount": amount, "currency": s["currency"]})
        elif live and nxt and nxt <= horizon:
            out["upcoming"].append({"id": s["id"], "name": name, "date": nxt.isoformat(), "kind": "renews",
                                    "in": (nxt - today).days, "amount": amount, "currency": s["currency"],
                                    "cycle": s.get("cycle") or "monthly"})

        hist = [h for h in (s.get("priceHistory") or []) if isinstance(h.get("amount"), (int, float))]
        if live and len(hist) >= 2 and hist[-1]["amount"] > hist[-2]["amount"] + 0.004:
            old, new = hist[-2]["amount"], hist[-1]["amount"]
            out["hikes"].append({"id": s["id"], "name": name, "from": old, "to": new, "since": hist[-1].get("d"),
                                 "pct": round((new - old) / old * 100, 1) if old else None,
                                 "extraPerYear": round((new - old) * pm / amount * 12, 2) if amount else None,
                                 "currency": s["currency"]})

    for t in out["totals"].values():
        t["monthly"], t["yearly"] = round(t["monthly"], 2), round(t["yearly"], 2)
    budget = settings.get("monthlyBudget")
    cur0 = default_cur or next(iter(out["totals"]), "")
    if isinstance(budget, (int, float)) and cur0 in out["totals"] and out["totals"][cur0]["monthly"] > budget:
        out["overBudget"] = {"budget": budget, "monthly": out["totals"][cur0]["monthly"], "currency": cur0}

    live_subs = [s for s in out["subs"] if s["status"] in LIVE]
    groups = {}
    for s in live_subs:
        if s.get("category"):
            groups.setdefault(str(s["category"]).lower(), []).append(s)
    for cat, items in sorted(groups.items()):
        if len(items) >= 2:
            out["overlaps"].append({"category": cat, "names": [x["name"] for x in items],
                                    "monthly": round(sum(x["monthly"] for x in items), 2),
                                    "currency": items[0]["currency"]})

    # Suggestions: one per subscription, strongest reason wins.
    seen, sugg = {}, {}
    for s in live_subs:
        key = norm_name(s["name"]) + "|" + norm_name(s.get("plan"))
        if key in seen:
            sugg[s["id"]] = ("cancel", f"looks like a duplicate of another {s['name']} subscription")
        seen[key] = s["id"]
    hikes = {h["id"]: h for h in out["hikes"]}
    soon = {u["id"]: u for u in out["upcoming"]}
    for s in live_subs:
        if s["id"] in sugg:
            continue
        usage = str(s.get("usage") or "").lower()
        u = soon.get(s["id"])
        if usage in ("never", "rarely"):
            sugg[s["id"]] = ("cancel", f"you said you use it {usage}")
        elif u and u["kind"] == "trial-ends" and u["in"] <= 7:
            sugg[s["id"]] = ("decide", f"free trial ends in {u['in']} day(s); cancel before {u['date']} unless you'll keep it")
        elif s["id"] in hikes and (hikes[s["id"]]["pct"] or 0) >= 10:
            sugg[s["id"]] = ("review", f"price went up {hikes[s['id']]['pct']}%; ask for a retention offer or a cheaper plan")
        elif u and u["kind"] == "renews" and (s.get("yearly", 0) >= 50) and cycle_of(s.get("cycle"))[1] >= 12 and \
                cycle_of(s.get("cycle"))[0] == "months":
            sugg[s["id"]] = ("decide", f"yearly renewal of {money(s['currency'], s['amount'])} in {u['in']} day(s)")
    for o in out["overlaps"]:
        items = sorted((s for s in live_subs if str(s.get("category") or "").lower() == o["category"]),
                       key=lambda s: ({"often": 0, "sometimes": 1}.get(str(s.get("usage")).lower(), 2), -s["monthly"]))
        for s in items[1:]:
            if s["id"] not in sugg:
                sugg[s["id"]] = ("review", f"one of {len(items)} {o['category']} subscriptions; keep the one you use most")
    by_id = {s["id"]: s for s in live_subs}
    for sid, (action, why) in sugg.items():
        s = by_id[sid]
        out["suggestions"].append({"id": sid, "name": s["name"], "action": action, "why": why,
                                   "yearlyCost": s["yearly"], "currency": s["currency"],
                                   "cancelUrl": s.get("cancelUrl")})
    out["suggestions"].sort(key=lambda x: ({"cancel": 0, "decide": 1, "review": 2}[x["action"]], -x["yearlyCost"]))
    out["upcoming"].sort(key=lambda u: u["date"])
    return out


def markdown(r, days):
    lines = []
    if r["totals"]:
        lines.append("**Total:** " + "; ".join(f"{money(c, t['monthly'])}/month ({money(c, t['yearly'])}/year, {t['count']} active)"
                                               for c, t in r["totals"].items()))
    if r.get("overBudget"):
        b = r["overBudget"]
        lines.append(f"Over your {money(b['currency'], b['budget'])} monthly budget by {money(b['currency'], b['monthly'] - b['budget'])}.")
    if r["renewed"]:
        lines.append("\n**Charged since last check:** " + ", ".join(f"{x['name']} {money(x['currency'], x['amount'])} on {x['on']}" for x in r["renewed"]))
    if r["upcoming"]:
        lines += [f"\n**Next {days} days**", "", "| Date | Subscription | Amount | |", "|---|---|---|---|"]
        for u in r["upcoming"]:
            what = "trial ends" if u["kind"] == "trial-ends" else ("today" if u["in"] == 0 else f"in {u['in']} d")
            lines.append(f"| {u['date']} | {u['name']} | {money(u['currency'], u['amount'])} | {what} |")
    if r["hikes"]:
        lines.append("\n**Price hikes:** " + "; ".join(
            f"{h['name']} {money(h['currency'], h['from'])} → {money(h['currency'], h['to'])} (+{h['pct']}%)" for h in r["hikes"]))
    if r["suggestions"]:
        lines.append("\n**Worth a look**")
        for s in r["suggestions"]:
            lines.append(f"- {s['action'].capitalize()} **{s['name']}**: {s['why']} ({money(s['currency'], s['yearlyCost'])}/year)")
    if r["skipped"]:
        lines.append("\nSkipped: " + ", ".join(str(x["name"]) for x in r["skipped"]))
    return "\n".join(lines).strip() or "No active subscriptions."


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 1
    today, days, md, path = date.today(), 30, False, None
    it = iter(argv)
    for a in it:
        if a == "--today":
            today = parse_date(next(it, "")) or today
        elif a == "--days":
            days = int(next(it, "30"))
        elif a == "--md":
            md = True
        else:
            path = a
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    r = build(data, today, days)
    print(markdown(r, days) if md else json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
