# Subscription Watcher: a Claude skill

Version 1.4.0 · [Changelog](CHANGELOG.md) · [Download](https://github.com/yaswanth8/subscription-watcher-skill/raw/main/dist/subscription-watcher.zip)

Paste your subscriptions, a screenshot of your App Store subscriptions page, or a bank statement, and Claude tells you what you really pay each month, what renews soon, which prices went up, and what's worth cancelling.

```
/subscription-watcher netflix 17.99, spotify 11.99 on the 12th, prime 139/yr renews dec 15, gym 25 every 2 weeks
/subscription-watcher   (then attach your card statement CSV)
check my subscriptions
my peacock trial ends nov 30, how do I make sure I'm not charged?
```

## What you get

```
You pay $145.89 a month ($1,750.63 a year) for 8 subscriptions.

Coming up (next 30 days)
| Date   | Subscription | Amount  |                        |
|--------|--------------|---------|------------------------|
| Nov 28 | Gym          | $25.00  | in 2 days              |
| Nov 30 | Max          | $16.99  | in 4 days              |
| Dec 15 | Amazon Prime | $139.00 | yearly: decide by then |

Price went up: Netflix $15.49 → $17.99 (+16%), about $30 more a year.

Worth a look
- Cancel Hulu: you said you barely watch it. Saves $119.88/year.
- Netflix, Hulu and Max overlap ($44.97/month). Keeping one saves up to $323/year.
```

- **Get under a number.** "I want to spend under $60 a month" gets the shortest list of cuts, least used first.
- **The year ahead.** Which months the big yearly renewals land in.
- **What if I dropped it?** See your new total before cancelling, or test keeping one streaming service at a time.
- **Savings so far.** Adds up what your cancellations and negotiated discounts have saved you.
- **Reads what you already have.** A typed list, a screenshot, renewal emails, or a CSV export from your bank or card. Recurring charges are found for you; you just confirm the list.
- **The real cost.** Weekly, every-2-weeks, quarterly and yearly plans are all turned into per month and per year, so a "$25 gym" shows up as the $54 a month it actually is.
- **Renewals and trials.** Everything charging in the next 30 days, and free trials about to turn into paid plans, with the date to cancel by.
- **Price hikes and overlaps.** Spots a price that went up and services that do the same job.
- **Worth it?** Tell it how often you use something and it works out the cost per use ($25 a gym visit), and spots when a yearly plan would save money on what you keep.
- **Family and shared plans.** Split a plan between people: your totals count only your share, and it tells you what each person owes.
- **Calendar reminders on any plan.** A `.ics` file with every renewal and trial end, with an alert a few days before.
- **A private dashboard.** On plans with artifacts, your list lives on a **Subscriptions** dashboard: a 30-day renewal timeline, where the money goes by category, a monthly budget, and buttons to edit, pause or mark cancelled. Elsewhere, Claude gives you a short list to paste back next time.
- **Reminders.** Where Claude can schedule tasks, a daily check tells you before anything renews. Otherwise, just say "check my subscriptions".
- **Cancel or negotiate scripts.** For any subscription: where to cancel it, the date access ends, and word-for-word scripts for chat, phone or email. Want to keep it cheaper instead? You get a target price, your leverage (years as a customer, a price hike, a rival's price) and a retention-offer script.
- **Discounts that expire.** Got 50% off for six months? It counts the discounted price and warns you before it ends, so you can ask again or cancel.
- **Help cancelling, safely.** Claude tells you where it must be cancelled (Apple, Google Play, PayPal or the service itself), what you'd lose, and how to ask for a retention offer. **It never cancels or changes anything without your live "yes"**, and never asks for passwords or card numbers.

Works on every Claude plan, Free included. Different currencies are totalled separately, never converted.

## Install

- **Claude.ai, any plan including Free**:
  1. Download [`dist/subscription-watcher.zip`](dist/subscription-watcher.zip).
  2. In Settings → Capabilities, turn on **Code execution and file creation** (called **Create and edit files** in newer layouts).
  3. Upload the zip in **Customize → Skills**.
- **Claude Code**: copy the `subscription-watcher/` folder into `~/.claude/skills/`.

## Inside

```
subscription-watcher/
├── SKILL.md                     the workflow: reading lists, the review, keeping it, checking
├── assets/subscriptions.html    the dashboard (an artifact with a small database)
├── scripts/find_recurring.py    finds subscriptions in a bank or card statement CSV
├── scripts/subs.py              totals, renewal dates, trials, price hikes, suggestions
├── scripts/check_update.py      tells you when a newer version is on GitHub
├── VERSION                      the installed version
└── references/
    ├── cancelling.md            where and how to cancel; loaded only when cancelling
    └── scheduling.md            renewal reminders; loaded only when scheduling
```

The scripts use only the Python standard library and read only the files you give them.

## Privacy

Your list stays in your own chat or your own private dashboard. Statements are read for merchant, date and amount; card and account numbers are dropped. The once-per-chat update check reads this repo's `subscription-watcher/VERSION` file (a few bytes) and sends nothing.

## Development

```
python3 -m unittest discover -s tests -v   # script tests
python3 tools/build.py                     # rebuild dist/ after any change
python3 tools/build.py --check             # CI: VERSION matches SKILL.md, dist matches source
```

Release: bump `subscription-watcher/VERSION`, the `Version:` line in `SKILL.md` and this README, add a CHANGELOG entry, run `tools/build.py`, commit, and tag `vX.Y.Z`. `evals/evals.json` holds the test prompts used to check the skill against plain Claude.

MIT licensed.
