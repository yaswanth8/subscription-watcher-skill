# Changelog

## 1.4.0 (2026-12-31)
- **Fit a budget**: `--fit 60` picks what to drop to get under a monthly number, least used first, and never offers to keep something unused over something used.
- **Year ahead**: `--forecast` shows real charges month by month, so yearly renewals and ending trials don't surprise you.
- **Fixed**: a trial that had already converted still showed as a trial; price rises from years ago were reported as new; shared plans ignored a discount when splitting; one biller with several prices (Apple, Google) was merged into one wrong line.
- Shorter instructions; 6 back-test cases in `tests/test_backtest.py`, 1 new eval.

## 1.3.0 (2026-12-24)
- **What if**: `subs.py --what-if hulu,max` shows the new monthly and yearly total before you cancel anything; `--yearly` tests moving to a yearly plan.
- **Rotation**: `--rotate streaming` keeps one service at a time instead of all of them, with the saving.
- **Saved so far**: `--saved` adds up what past cancellations and discounts have saved. The dashboard now stamps the cancel date.
- **Fixed**: calendar reminders for renewals on the 29th to 31st skipped shorter months.
- Shorter instructions; new tests, 1 new eval; README version line corrected.

## 1.2.0 (2026-12-15)
- **Cancel kit**: `subs.py --cancel ID --md` gives the route for how it's billed (`billedVia`: Apple, Google, Amazon, PayPal, carrier or direct), the paid-through date, the yearly saving and ready-to-say scripts: a chat or phone line, a written cancellation email, and a dispute note for a charge after cancelling.
- **Negotiate instead**: `--want lower` adds a target price (about 40% off, or the lowest price ever paid), the user's leverage (years as a customer from `since`, a price hike, a rival's price from `competitor`) and a retention-offer script with one follow-up line.
- **Discounts that expire**: an accepted retention offer goes in `offer` (`amount`, `ends`); totals use the discounted price until it ends, the review warns 30 days before ("ask again or cancel"), and the calendar file gets an event. The dashboard shows the discounted price and when it ends.
- `references/cancelling.md` now covers retention tactics and where offers are common; corrected the cancel-online note (state laws, not an FTC rule). 3 new tests, 1 new eval.

## 1.1.0 (2026-12-10)
- **Cost per use**: `usesPerMonth` gives `costPerUse`; at or above `settings.maxCostPerUse` (default 10) it becomes a "review" suggestion.
- **Yearly plan switch**: `annualPrice` on a monthly subscription shows the yearly saving as a "switch" suggestion when they use it.
- **Shared plans**: `split` counts only the user's share in totals and lists what each other person owes (dashboard totals too).
- **Calendar file**: `subs.py --ics` writes repeating renewal events and trial-end events with alerts.
- SKILL.md tightened; 3 new tests, 2 new evals.

## 1.0.0 (2026-11-26)
- `/subscription-watcher` with a pasted list, a screenshot, receipts or a bank/card statement CSV: monthly and yearly totals, renewals in the next 30 days, free trials about to convert, price hikes, overlapping services, and what's worth cancelling with the yearly saving.
- `scripts/find_recurring.py` finds subscriptions in a statement export (most US, UK and EU bank formats); `scripts/subs.py` rolls renewal dates forward and builds the review.
- Subscriptions dashboard artifact (a 30-day renewal runway, category split, edit/pause/"I cancelled it", budget and reminder settings), or a paste-back list on plans without artifacts.
- Cancelling guide: the right place to cancel (Apple, Google Play, PayPal or the service), what you lose, retention offers, and no change to any account without a live yes.
- Daily renewal reminders where Claude can schedule tasks; once-per-chat update check.
