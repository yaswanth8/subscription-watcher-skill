#!/usr/bin/env python3
"""Roll renewal dates forward and report what a subscription list costs and what needs attention.

Usage:
    python3 subs.py subs.json [--today YYYY-MM-DD] [--days 30] [--md]
    python3 subs.py subs.json --ics renewals.ics     also write a calendar file (renewals, trial ends, alerts)
    python3 subs.py subs.json --cancel ID [--want cancel|lower] [--md]
                                                     a cancel-or-negotiate kit: route, paid-through date, what
                                                     is lost, a target price and ready-to-say scripts
    python3 subs.py subs.json --what-if hulu,max [--yearly spotify] [--md]
                                                     the new total if these are dropped (or moved to their yearly plan)
    python3 subs.py subs.json --rotate streaming [--keep netflix] [--md]
                                                     keep one at a time in a category instead of all of them
    python3 subs.py subs.json --fit 60 [--md]        what to cut to get under a monthly amount, least used first
    python3 subs.py subs.json --forecast [--md]      what is charged in each of the next 12 months
    python3 subs.py subs.json --saved [--md]         what past cancellations and discounts have saved so far

subs.json is either a list of subscriptions or {"subs": [...], "settings": {...}}.
One subscription (only name, amount and cycle are required):
  {"id": "netflix", "name": "Netflix", "plan": "Standard", "amount": 17.99, "currency": "USD",
   "cycle": "monthly",                 # weekly | monthly | quarterly | yearly | "every 6 months"
   "nextRenewal": "2026-12-03",        # or "start": first charge date, and it is worked out
   "status": "active",                 # active | trial | paused | cancelling | cancelled
   "trialEnds": null,                  # for a trial, amount is the price once the trial ends
   "category": "streaming", "usage": "rarely",   # often | sometimes | rarely | never
   "priceHistory": [{"d": "2026-01-03", "amount": 15.49}, {"d": "2026-07-03", "amount": 17.99}],
   "cancelUrl": "https://...", "notes": "",
   "usesPerMonth": 2,                  # optional: cost per use is worked out
   "annualPrice": 99.99,               # optional: price of the yearly plan, for monthly subscriptions
   "split": 4,                         # optional: people sharing the cost, the user included
   "billedVia": "apple",               # optional: apple | google | amazon | paypal | carrier | direct
   "since": "2021-04-01",              # optional: customer since (leverage when negotiating)
   "cancelledOn": "2026-09-14",        # set when it is cancelled; --saved counts from here
   "competitor": {"name": "YouTube TV", "amount": 72.99},   # optional: a rival offer to cite
   "offer": {"amount": 8.99, "ends": "2027-03-01", "note": "retention, 50% off"}}
                                       # optional: an accepted discount; amount is the normal price
settings (optional): {"currency": "USD", "remindDays": 3, "monthlyBudget": 120, "maxCostPerUse": 10}

Shared plans: monthly/yearly and the totals count only the user's share (amount / split);
"shared" lists what each other person owes per charge.

Prints JSON (or Markdown with --md):
  subs        every subscription with nextRenewal rolled past today and monthly/yearly cost added;
              save these back so the dashboard stays current
  renewed     subscriptions whose renewal date passed since it was last set (they have charged)
  upcoming    renewals and trial ends in the next --days days, soonest first
  hikes       the latest price is higher than the one before it, within the last year
  overlaps    two or more active subscriptions in the same category
  suggestions what to cancel, decide on or review, with its yearlyCost (what cancelling would save)
  totals      per currency: monthly, yearly, count (no currency conversion is done)
  shared      split plans: the user's share and what each other person owes per charge
  switch      monthly subscriptions with a cheaper yearly plan: the yearly saving
  offers      accepted discounts: what is paid now, and when the price goes back up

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


def amount_of(v):
    try:
        return round(float(re.sub(r"[$₹£€¥,\s]|\b[A-Z]{3}\b", "", str(v))), 2)
    except (TypeError, ValueError):
        return None


def build(data, today, days):
    rows = data.get("subs") if isinstance(data, dict) else data
    settings = data.get("settings", {}) if isinstance(data, dict) else {}
    default_cur = settings.get("currency") or ""
    out = {"today": today.isoformat(), "subs": [], "renewed": [], "upcoming": [], "hikes": [],
           "overlaps": [], "suggestions": [], "totals": {}, "skipped": [], "shared": [], "switch": [], "offers": []}
    horizon = today + timedelta(days=days)
    ids = set()

    for raw in rows or []:
        s = dict(raw)
        name = s.get("name")
        cyc = cycle_of(s.get("cycle"))
        amount = amount_of(s.get("amount"))
        if not name or amount is None or cyc is None:
            out["skipped"].append({"name": name, "why": "needs name, a numeric amount and a known cycle"})
            continue
        kind, n = cyc
        s["amount"], s["currency"] = amount, s.get("currency") or default_cur
        s["status"] = s.get("status") or "active"
        base = s.get("id") or (norm_name(name)[:40] or "sub")
        s["id"], k = base, 2
        while s["id"] in ids:  # two plans with one name stay two rows
            s["id"], k = f"{base}-{k}", k + 1
        ids.add(s["id"])
        ended = parse_date(s.get("trialEnds")) if s["status"] == "trial" else None
        nxt = parse_date(s.get("nextRenewal")) or parse_date(s.get("start"))
        if ended and ended < today:  # the trial converted: it is a paid subscription now
            s["status"] = "active"
            if not nxt:
                nxt = ended
                raw = dict(raw, nextRenewal=s["trialEnds"])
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
        try:
            split = max(1, int(s.get("split") or 1))
        except (TypeError, ValueError):
            split = 1
        offer = s.get("offer") if isinstance(s.get("offer"), dict) else None
        offer_end = parse_date(offer.get("ends")) if offer else None
        try:
            paid = round(float(offer.get("amount")), 2) if offer and (not offer_end or offer_end > today) else amount
        except (TypeError, ValueError):
            paid = amount
        if offer and paid != amount and s["status"] in LIVE:
            out["offers"].append({"id": s["id"], "name": name, "now": paid, "normal": amount, "ends": offer_end.isoformat() if offer_end else None,
                                  "in": (offer_end - today).days if offer_end else None, "currency": s["currency"], "note": offer.get("note", "")})
            if offer_end and offer_end <= horizon:
                out["upcoming"].append({"id": s["id"], "name": name, "date": offer_end.isoformat(), "kind": "offer-ends",
                                        "in": (offer_end - today).days, "amount": amount, "currency": s["currency"]})
        s["paidNow"] = paid
        pm = paid * per_month(kind, n) / split
        s["monthly"], s["yearly"] = round(pm, 2), round(pm * 12, 2)
        if split > 1 and s["status"] in LIVE:
            out["shared"].append({"id": s["id"], "name": name, "split": split, "yourShare": round(paid / split, 2),
                                  "eachOtherOwes": round(paid / split, 2), "othersOwe": round(paid - paid / split, 2),
                                  "currency": s["currency"], "cycle": s.get("cycle") or "monthly"})
        try:
            uses = float(s.get("usesPerMonth")) if s.get("usesPerMonth") not in (None, "") else None
        except (TypeError, ValueError):
            uses = None
        if uses is not None:
            s["costPerUse"] = round(pm / uses, 2) if uses > 0 else None
        try:
            annual = float(s.get("annualPrice")) if s.get("annualPrice") not in (None, "") else None
        except (TypeError, ValueError):
            annual = None
        if annual and kind == "months" and n == 1 and s["status"] in LIVE and annual < amount * 12 - 0.5:
            out["switch"].append({"id": s["id"], "name": name, "monthlyNow": amount, "annualPrice": annual,
                                  "saves": round(amount * 12 - annual, 2), "currency": s["currency"]})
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
                                    "in": (nxt - today).days, "amount": s["paidNow"], "currency": s["currency"],
                                    "cycle": s.get("cycle") or "monthly"})

        hist = [h for h in (s.get("priceHistory") or []) if isinstance(h.get("amount"), (int, float))]
        since = parse_date(hist[-1].get("d")) if hist else None
        if live and len(hist) >= 2 and hist[-1]["amount"] > hist[-2]["amount"] + 0.004 and (not since or (today - since).days <= 365):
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
    soon = {}
    for u in out["upcoming"]:
        if u["id"] not in soon or u["kind"] == "offer-ends":
            soon[u["id"]] = u
    for s in live_subs:
        if s["id"] in sugg:
            continue
        usage = str(s.get("usage") or "").lower()
        u = soon.get(s["id"])
        max_cpu = settings.get("maxCostPerUse") or 10
        if u and u["kind"] == "offer-ends":
            sugg[s["id"]] = ("decide", f"discount ends {u['date']} and the price goes back to {money(s['currency'], s['amount'])}; ask for a new offer or cancel before then")
        elif usage in ("never", "rarely") or s.get("costPerUse", 0) is None:
            sugg[s["id"]] = ("cancel", f"you said you use it {usage or 'never'}")
        elif s.get("costPerUse") and s["costPerUse"] >= max_cpu:
            sugg[s["id"]] = ("review", f"costs {money(s['currency'], s['costPerUse'])} per use at {float(s['usesPerMonth']):g} uses a month")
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
    for w in out["switch"]:
        if w["id"] not in sugg and str(by_id[w["id"]].get("usage") or "").lower() in ("often", "sometimes", ""):
            out["suggestions"].append({"id": w["id"], "name": w["name"], "action": "switch",
                                       "why": f"the yearly plan ({money(w['currency'], w['annualPrice'])}) saves {money(w['currency'], w['saves'])} a year if you'll keep it",
                                       "yearlyCost": w["saves"], "currency": w["currency"], "cancelUrl": None})
    out["suggestions"].sort(key=lambda x: ({"cancel": 0, "decide": 1, "review": 2, "switch": 3}[x["action"]], -x["yearlyCost"]))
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
            what = {"trial-ends": "trial ends", "offer-ends": "discount ends, back to full price"}.get(u["kind"]) or ("today" if u["in"] == 0 else f"in {u['in']} d")
            lines.append(f"| {u['date']} | {u['name']} | {money(u['currency'], u['amount'])} | {what} |")
    if r["hikes"]:
        lines.append("\n**Price hikes:** " + "; ".join(
            f"{h['name']} {money(h['currency'], h['from'])} → {money(h['currency'], h['to'])} (+{h['pct']}%)" for h in r["hikes"]))
    if r.get("shared"):
        lines.append("\n**Shared plans:** " + "; ".join(
            f"{x['name']} split {x['split']} ways: you pay {money(x['currency'], x['yourShare'])}, each other person owes {money(x['currency'], x['eachOtherOwes'])} per charge"
            for x in r["shared"]))
    if r["suggestions"]:
        lines.append("\n**Worth a look**")
        for s in r["suggestions"]:
            lines.append(f"- {s['action'].capitalize()} **{s['name']}**: {s['why']} ({money(s['currency'], s['yearlyCost'])}/year)")
    if r["skipped"]:
        lines.append("\nSkipped: " + ", ".join(str(x["name"]) for x in r["skipped"]))
    return "\n".join(lines).strip() or "No active subscriptions."


# ---------- cancel or negotiate ----------

ROUTES = {
    "apple": "Billed by Apple: cancel in Settings > [your name] > Subscriptions, or https://apps.apple.com/account/subscriptions. The service itself can't cancel it.",
    "google": "Billed by Google Play: Play Store > profile > Payments & subscriptions > Subscriptions, or https://play.google.com/store/account/subscriptions.",
    "amazon": "Billed by Amazon: Your Account > Memberships & Subscriptions.",
    "paypal": "Billed through PayPal: cancel on the service first; PayPal > Settings > Payments > Manage automatic payments stops future pulls.",
    "carrier": "Billed by your phone or TV provider: cancel in that provider's account or by calling them.",
}
TARGET = 0.6  # ask for about 40% off; services that offer retention deals often go to 30-50%


def years_between(a, b):
    return (b - a).days / 365.25


def cancel_kit(r, sid, want, today):
    s = next((x for x in r["subs"] if x["id"] == sid or norm_name(x["name"]) == norm_name(sid)), None)
    if not s:
        return {"error": f"no subscription with id {sid}"}
    cur, amt = s["currency"], s.get("paidNow", s["amount"])
    hist = [h["amount"] for h in s.get("priceHistory") or [] if isinstance(h.get("amount"), (int, float))]
    lowest = min(hist) if hist else None
    target = round(min(amt * TARGET, lowest) if lowest and lowest < amt else amt * TARGET, 2)
    since = parse_date(s.get("since"))
    tenure = int(years_between(since, today)) if since else 0
    hike = next((h for h in r["hikes"] if h["id"] == s["id"]), None)
    comp = s.get("competitor") if isinstance(s.get("competitor"), dict) else None
    leverage = []
    if tenure >= 1:
        leverage.append(f"a customer for {tenure} year{'s' if tenure != 1 else ''}")
    if hike:
        leverage.append(f"the price went up from {money(cur, hike['from'])} to {money(cur, hike['to'])}")
    if comp and comp.get("name"):
        leverage.append(f"{comp['name']} is {money(cur, float(comp['amount']))}" if comp.get("amount") else f"considering {comp['name']}")
    paid_through = s.get("nextRenewal")
    why = "; ".join(leverage)
    lower = (f"Hi, I'd like to talk about my {s['name']} {s.get('plan') or 'plan'}. "
             + (f"I've been {leverage[0]}" + (f", and {', and '.join(leverage[1:])}" if len(leverage) > 1 else "") + ". " if leverage else "")
             + f"At {money(cur, amt)} it's more than I want to pay, so I'm planning to cancel. "
             + f"Is there a discount, promotion or cheaper plan you can offer? Something around {money(cur, target)} would keep me.")
    cancel = (f"Hi, I'd like to cancel my {s['name']} subscription, effective at the end of the current billing period"
              + (f" ({paid_through})" if paid_through else "") + ". I don't want a discount or a pause, thank you. "
              + "Please confirm the cancellation date, that no further charges will be made, and send it to me in writing.")
    email = (f"Subject: Cancel my {s['name']} subscription\n\nHello,\n\nPlease cancel my {s['name']} subscription"
             + (f" ({s.get('plan')})" if s.get("plan") else "") + f" effective at the end of the current billing period"
             + (f" ({paid_through})" if paid_through else "") + ", and confirm in writing that no further charges will be made.\n\n"
             + "Account email: [your account email]\n\nThank you,\n[your name]")
    dispute = (f"I cancelled {s['name']} on [date] (confirmation attached) and was charged {money(cur, amt)} on [date] after that. "
               "Please refund this charge.")
    return {"id": s["id"], "name": s["name"], "want": want, "amount": amt, "currency": cur, "yearlySaving": s["yearly"],
            "route": ROUTES.get(str(s.get("billedVia") or "").lower(),
                                f"Billed directly: use {s['cancelUrl']}" if s.get("cancelUrl") else "Billed directly: find the service's own cancel page (one search, official help page only)."),
            "paidThrough": paid_through, "target": target, "leverage": leverage,
            "scripts": {"lower": lower, "cancel": cancel, "email": email, "dispute": dispute}}


def kit_md(k):
    if k.get("error"):
        return k["error"]
    cur = k["currency"]
    out = [f"**{k['name']}**: {money(cur, k['amount'])}, {money(cur, k['yearlySaving'])} a year.", "", f"- Route: {k['route']}"]
    if k["paidThrough"]:
        out.append(f"- Access usually lasts until {k['paidThrough']}; cancelling early rarely refunds.")
    if k["want"] == "lower":
        out += [f"- Aim for about {money(cur, k['target'])}." + (f" Your leverage: {'; '.join(k['leverage'])}." if k["leverage"] else ""),
                "", "Say this (chat or phone):", "", f"> {k['scripts']['lower']}", "",
                "If the first answer is no, ask once more: \"Is there anything else, a pause or a smaller plan? Otherwise please go ahead and cancel.\" Then mean it."]
    else:
        out += ["", "Say this (chat or phone):", "", f"> {k['scripts']['cancel']}", "", "Or in writing:", "", "```", k["scripts"]["email"].replace("\\n", "\n"), "```"]
    out += ["", "Keep the confirmation. If a charge shows up after the cancel date, send this to the service, then to your card issuer:",
            "", f"> {k['scripts']['dispute']}"]
    return "\n".join(out)


# ---------- what-if, rotation, savings so far ----------

def find(subs, key):
    k = norm_name(key)
    return next((s for s in subs if s["id"] == key or norm_name(s["id"]) == k or norm_name(s["name"]) == k), None)


def what_if(r, drop, yearly):
    live = [s for s in r["subs"] if s["status"] in LIVE]
    res = {"changes": [], "unknown": [], "totals": {}}
    for key, how in [(k, "drop") for k in drop] + [(k, "yearly") for k in yearly]:
        s = find(live, key)
        if not s or any(c["id"] == s["id"] for c in res["changes"]):
            res["unknown"] += [] if s else [key]
            continue
        saves = s["yearly"]
        if how == "yearly":
            sw = next((w for w in r["switch"] if w["id"] == s["id"]), None)
            if not sw:
                res["unknown"].append(f"{s['name']} (no cheaper yearly price saved)")
                continue
            saves = round(sw["saves"] / max(1, int(s.get("split") or 1)), 2)
        res["changes"].append({"id": s["id"], "name": s["name"], "how": how, "savesPerYear": saves, "currency": s["currency"]})
    for cur, t in r["totals"].items():
        cut = round(sum(c["savesPerYear"] for c in res["changes"] if c["currency"] == cur), 2)
        res["totals"][cur] = {"monthlyNow": t["monthly"], "monthlyAfter": round((t["yearly"] - cut) / 12, 2),
                              "yearlyNow": t["yearly"], "yearlyAfter": round(t["yearly"] - cut, 2), "savesPerYear": cut}
    return res


def what_if_md(w):
    out = []
    if w["changes"]:
        out.append("If you " + ", ".join(f"{'drop' if c['how'] == 'drop' else 'move to yearly'} {c['name']}" for c in w["changes"]) + ":")
        out += [f"- {money(c, t['monthlyNow'])} a month becomes {money(c, t['monthlyAfter'])}. That saves {money(c, t['savesPerYear'])} a year."
                for c, t in w["totals"].items() if t["savesPerYear"]]
    if w["unknown"]:
        out.append("Not counted: " + ", ".join(w["unknown"]) + ".")
    return "\n".join(out) or "Name the subscriptions to drop, separated by commas."


def rotate(r, category, keep, today):
    """Monthly plans in one category, taken one month each in turn. Yearly plans are paid already, so they stay."""
    live = [s for s in r["subs"] if s["status"] in LIVE and str(s.get("category") or "").lower() == category.lower()]
    kept_ids = {s["id"] for s in (find(live, k) for k in keep) if s}
    turn = [s for s in live if s["id"] not in kept_ids and cycle_of(s.get("cycle")) == ("months", 1)]
    turn.sort(key=lambda s: ({"often": 0, "sometimes": 1}.get(str(s.get("usage")).lower(), 2), s["name"]))
    if len({s["currency"] for s in live}) > 1:
        return {"error": "these are in different currencies"}
    if len(turn) < 2:
        return {"error": f"needs two or more monthly {category} subscriptions to rotate"}
    now = round(sum(s["yearly"] for s in turn), 2)
    after = round(now / len(turn), 2)
    first = date(today.year, today.month, 1)
    return {"category": category, "currency": turn[0]["currency"], "stay": [s["name"] for s in live if s not in turn],
            "schedule": [{"month": add_months(first, i + 1, 1).isoformat()[:7], "name": turn[i % len(turn)]["name"],
                          "amount": round(turn[i % len(turn)]["monthly"], 2)} for i in range(max(len(turn), 6))],
            "yearlyNow": now, "yearlyAfter": after, "savesPerYear": round(now - after, 2)}


def rotate_md(x):
    if x.get("error"):
        return x["error"][0].upper() + x["error"][1:] + "."
    cur = x["currency"]
    out = [f"One {x['category']} service at a time: {money(cur, x['yearlyNow'])} a year becomes about {money(cur, x['yearlyAfter'])}, saving {money(cur, x['savesPerYear'])}.", "",
           "| Month | Have | Cost |", "|---|---|---:|"]
    out += [f"| {m['month']} | {m['name']} | {money(cur, m['amount'])} |" for m in x["schedule"]]
    if x["stay"]:
        out += ["", f"Staying all year: {', '.join(x['stay'])}."]
    out += ["", "Cancel each one right after its month starts so it does not renew. Check that rejoining keeps your price and watch list."]
    return "\n".join(out)


def fit(r, limit, cur=None):
    """Cut the least-used first (then the dearest) until the monthly total is under the limit."""
    cur = cur or next(iter(r["totals"]), "")
    now = r["totals"].get(cur, {}).get("monthly", 0.0)
    live = [s for s in r["subs"] if s["status"] in LIVE and s["currency"] == cur]
    rank = {"never": 0, "rarely": 1, "sometimes": 3, "often": 4}
    live.sort(key=lambda s: (rank.get(str(s.get("usage") or "").lower(), 2), -s["monthly"]))
    left, cuts = now, []
    for s in live:
        if left <= limit:
            break
        cuts.append(s)
        left -= s["monthly"]
    # Give back a cut that turned out not to be needed, the most used first; never one they hardly use.
    for s in reversed(cuts[:]):
        if rank.get(str(s.get("usage") or "").lower(), 2) >= 2 and left + s["monthly"] <= limit:
            cuts.remove(s)
            left += s["monthly"]
    return {"limit": limit, "currency": cur, "monthlyNow": now, "monthlyAfter": round(max(left, 0), 2),
            "cut": [{"id": s["id"], "name": s["name"], "monthly": s["monthly"], "usage": s.get("usage")} for s in cuts],
            "keep": [s["name"] for s in live if s not in cuts], "usageUnknown": [s["name"] for s in live if not s.get("usage")]}


def fit_md(f):
    cur = f["currency"]
    if not f["cut"]:
        return f"Already under: {money(cur, f['monthlyNow'])} a month against {money(cur, f['limit'])}."
    out = [f"To get from {money(cur, f['monthlyNow'])} to under {money(cur, f['limit'])} a month, drop:"]
    out += [f"- {c['name']} {money(cur, c['monthly'])}" + (f" (used {c['usage']})" if c["usage"] else "") for c in f["cut"]]
    out.append(f"That leaves {money(cur, f['monthlyAfter'])}: {', '.join(f['keep']) or 'nothing'}.")
    if f["usageUnknown"]:
        out.append(f"How often do you use {', '.join(f['usageUnknown'])}? The answer could change this list.")
    return "\n".join(out)


def forecast(r, today, months=12):
    """Real charges by calendar month, the user's share only. A discount or a trial counts until its end date."""
    first = date(today.year, today.month, 1)
    keys = [add_months(first, i, 1).isoformat()[:7] for i in range(months + 1)]
    rows, undated = {}, []
    for s in r["subs"]:
        if s["status"] not in LIVE:
            continue
        kind, n = cycle_of(s.get("cycle"))
        d = parse_date(s.get("trialEnds")) if s["status"] == "trial" else None
        d = d or parse_date(s.get("nextRenewal"))
        if not d:
            undated.append(s["name"])
            continue
        o = s.get("offer") if isinstance(s.get("offer"), dict) else {}
        end, anchor = parse_date(o.get("ends")), int(s.get("billingDay") or d.day)
        while d.isoformat()[:7] <= keys[-1]:
            price = s["paidNow"] if not end or d < end else s["amount"]
            m = rows.setdefault(s["currency"], {k: {"total": 0.0, "big": []} for k in keys})[d.isoformat()[:7]]
            part = price / max(1, int(s.get("split") or 1))
            m["total"] = round(m["total"] + part, 2)
            if kind == "months" and n >= 3:
                m["big"].append(f"{s['name']} {part:,.2f}")
            d = step(d, kind, n, anchor)
    return {"currencies": rows, "undated": undated, "partial": keys[0]}


def forecast_md(f):
    out = []
    for cur, ms in f["currencies"].items():
        full = {k: v for k, v in ms.items() if k != f["partial"]}
        top = max(full, key=lambda k: full[k]["total"])
        out += [f"Next 12 full months: {money(cur, sum(v['total'] for v in full.values()))}. Heaviest: {top} at {money(cur, full[top]['total'])}.", "",
                "| Month | Charged | Not monthly |", "|---|---:|---|"]
        out += [f"| {k}{' (rest of)' if k == f['partial'] else ''} | {money(cur, v['total'])} | {', '.join(v['big']) or '-'} |" for k, v in ms.items()]
    if f["undated"]:
        out += ["", f"No renewal date, not counted: {', '.join(f['undated'])}."]
    return "\n".join(out) or "No active subscriptions."


def saved(r, today):
    rows, undated = [], []
    for s in r["subs"]:
        on = parse_date(s.get("cancelledOn"))
        if s["status"] == "cancelled":
            if not on:
                undated.append(s["name"])
            elif on <= today:
                rows.append({"name": s["name"], "how": "cancelled", "since": on.isoformat(), "currency": s["currency"],
                             "saved": round(s["yearly"] * (today - on).days / 365.25, 2)})
        o = s.get("offer") if isinstance(s.get("offer"), dict) else None
        start = parse_date(o.get("start")) if o else None
        if start and start <= today and s["status"] != "cancelled":
            end = min(parse_date(o.get("ends")) or today, today)
            cyc = cycle_of(s.get("cycle"))
            gap = (s["amount"] - float(o.get("amount") or s["amount"])) * per_month(*cyc) * 12 / max(1, int(s.get("split") or 1))
            rows.append({"name": s["name"], "how": "discount", "since": start.isoformat(), "currency": s["currency"],
                         "saved": round(max(gap, 0) * max((end - start).days, 0) / 365.25, 2)})
    totals = {}
    for x in rows:
        totals[x["currency"]] = round(totals.get(x["currency"], 0) + x["saved"], 2)
    return {"rows": sorted(rows, key=lambda x: -x["saved"]), "totals": totals, "undated": undated}


def saved_md(v):
    if not v["rows"]:
        return "Nothing to count yet." + (f" Add a cancel date for {', '.join(v['undated'])}." if v["undated"] else "")
    out = ["Saved so far: " + "; ".join(money(c, t) for c, t in v["totals"].items()) + "."]
    out += [f"- {x['name']}: {money(x['currency'], x['saved'])} ({x['how']} since {x['since']})" for x in v["rows"]]
    if v["undated"]:
        out.append(f"No cancel date, not counted: {', '.join(v['undated'])}.")
    return "\n".join(out)


def _ics_text(t):
    return re.sub(r"([,;\\])", r"\\\1", str(t)).replace("\n", "\\n")


def ics(r, settings):
    remind = int(settings["remindDays"]) if settings.get("remindDays") is not None else 3
    rule = {"weekly": "FREQ=WEEKLY", "biweekly": "FREQ=WEEKLY;INTERVAL=2", "monthly": "FREQ=MONTHLY",
            "quarterly": "FREQ=MONTHLY;INTERVAL=3", "semiannual": "FREQ=MONTHLY;INTERVAL=6", "yearly": "FREQ=YEARLY"}
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//subscription-watcher//EN", "CALSCALE:GREGORIAN"]
    stamp = r["today"].replace("-", "") + "T000000Z"

    def event(uid, day, title, desc, rrule=None):
        d0 = day.replace("-", "")
        d1 = (parse_date(day) + timedelta(days=1)).isoformat().replace("-", "")
        lines.extend(["BEGIN:VEVENT", f"UID:{uid}@subscription-watcher", f"DTSTAMP:{stamp}",
                      f"DTSTART;VALUE=DATE:{d0}", f"DTEND;VALUE=DATE:{d1}", f"SUMMARY:{_ics_text(title)}",
                      f"DESCRIPTION:{_ics_text(desc)}"] + ([f"RRULE:{rrule}"] if rrule else []) +
                     ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_ics_text(title)}", f"TRIGGER:-P{remind}D", "END:VALARM", "END:VEVENT"])
    for s in r["subs"]:
        o = s.get("offer") if isinstance(s.get("offer"), dict) else None
        if o and parse_date(o.get("ends")) and o["ends"] > r["today"] and s["status"] in LIVE:
            event(f"{s['id']}-offer", o["ends"][:10], f"{s['name']} discount ends",
                  f"Back to {money(s['currency'], s['amount'])}. Ask for a new offer or cancel before today.")
        if s["status"] == "trial" and s.get("trialEnds"):
            event(f"{s['id']}-trial", s["trialEnds"], f"{s['name']} trial ends", f"Cancel before today or it converts to {money(s['currency'], s['amount'])}.")
        elif s["status"] in LIVE and s.get("nextRenewal"):
            c = ALIASES.get(str(s.get("cycle") or "monthly").lower(), str(s.get("cycle") or "monthly").lower())
            rr = rule.get(c)
            anchor = int(s.get("billingDay") or 1)
            if rr and "MONTHLY" in rr and anchor > 28:  # a plain monthly rule skips months without a 29th, 30th or 31st
                rr += f";BYMONTHDAY={','.join(str(d) for d in range(28, anchor + 1))};BYSETPOS=-1"
            event(s["id"], s["nextRenewal"], f"{s['name']} renews {money(s['currency'], s['amount'])}",
                  "Keep it, or cancel before this date.", rr)
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 1
    today, days, md, path, ics_path = date.today(), 30, False, None, None
    cancel_id, want, view = None, "cancel", None
    names = {"--what-if": [], "--yearly": [], "--keep": []}
    category, limit = None, None
    it = iter(argv)
    for a in it:
        if a == "--today":
            today = parse_date(next(it, "")) or today
        elif a == "--days":
            days = int(next(it, "30"))
        elif a == "--md":
            md = True
        elif a == "--cancel":
            cancel_id = next(it, None)
        elif a in names:
            view = "what-if" if a != "--keep" else view
            names[a] = [x.strip() for x in next(it, "").split(",") if x.strip()]
        elif a == "--rotate":
            view, category = "rotate", next(it, "")
        elif a in ("--saved", "--forecast"):
            view = a[2:]
        elif a == "--fit":
            view, limit = "fit", amount_of(next(it, ""))
            if limit is None:
                print("--fit needs a monthly amount, like --fit 60", file=sys.stderr)
                return 1
        elif a == "--want":
            want = next(it, "cancel")
        elif a == "--ics":
            ics_path = next(it, None)
        else:
            path = a
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    r = build(data, today, days)
    if view:
        res, fmt = {"what-if": lambda: (what_if(r, names["--what-if"], names["--yearly"]), what_if_md),
                    "rotate": lambda: (rotate(r, category, names["--keep"], today), rotate_md),
                    "fit": lambda: (fit(r, limit), fit_md), "forecast": lambda: (forecast(r, today), forecast_md),
                    "saved": lambda: (saved(r, today), saved_md)}[view]()
        print(fmt(res) if md else json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    if cancel_id:
        k = cancel_kit(r, cancel_id, "lower" if str(want).startswith(("lower", "neg", "disc")) else "cancel", today)
        print(kit_md(k) if md else json.dumps(k, ensure_ascii=False, indent=1))
        return 1 if k.get("error") else 0
    if ics_path:
        with open(ics_path, "w", encoding="utf-8", newline="") as f:
            f.write(ics(r, data.get("settings", {}) if isinstance(data, dict) else {}))
    print(markdown(r, days) if md else json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
