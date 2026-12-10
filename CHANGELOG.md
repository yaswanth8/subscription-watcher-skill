# Changelog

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
