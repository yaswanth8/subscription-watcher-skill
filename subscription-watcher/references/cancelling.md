# Cancelling, downgrading and lowering a bill

Read this before helping the user cancel, pause, downgrade or negotiate anything. The user owns the account; Claude helps them do it faster and catches the traps.

## The one rule

Nothing changes on an account without the user's live "yes" to that exact change, given after they've seen what happens (when access ends, refund or not, what they lose). A scheduled or unattended run never cancels anything: it reminds, and stops there.

Never ask for a password, one-time code, full card number or security answer. If a step needs one, the user types it themselves.

## Find the route (cheapest first)

1. **Where it's billed decides where it's cancelled.** A subscription bought through the Apple App Store, Google Play, Amazon (Channels, Subscribe & Save), PayPal, a phone carrier or a TV/cable bundle is cancelled *there*, not on the service's own site. Ask "does the charge on your statement say Apple, Google, PayPal or the service's own name?" only if the source isn't already clear from the statement description.
   - Apple: Settings → [your name] → Subscriptions (iPhone), or `https://apps.apple.com/account/subscriptions`
   - Google Play: Play Store → profile → Payments & subscriptions → Subscriptions, or `https://play.google.com/store/account/subscriptions`
   - PayPal: Settings → Payments → Manage automatic payments
2. **Billed directly**: one web search for `how to cancel <service> <current year>`, using only the service's own help page or a major outlet dated this year. Account pages move; an old guide sends people in circles. Save the help or account URL as the subscription's `cancelUrl` so next time costs nothing.
3. **Hard-to-cancel services** (gyms, some newspapers, satellite TV): the help page often says "call" or "visit". Give the number and hours from the official page, and offer a two-line script: "I'd like to cancel my membership effective at the end of this billing period. Please confirm the cancellation date and that no further charges will be made." In the US, several states (California, for one) require that a subscription started online can be cancelled online; mention it only if the user is being stonewalled, and point to their state attorney general's consumer page.

## Before they cancel, say in one line each (only what applies)

- **Paid-through date**: access usually continues until the next renewal; cancelling early rarely refunds.
- **Yearly plans**: some refund pro-rata in the first weeks; say "ask for a pro-rata refund" if the renewal was within about 30 days.
- **What's lost**: saved data, playlists, cloud files, loyalty or price-lock ("grandfathered") rates that won't come back.
- **Cheaper alternatives** worth a sentence: an ad-supported or basic tier, an annual plan if they're keeping it anyway (often ~15–20% cheaper), a family or student plan they qualify for, or a bundle they already pay for (a phone or card perk that includes the same service). Don't push; one line.

## Cancel kit and scripts

`python3 scripts/subs.py subs.json --cancel <id> --md` (add `--want lower` to negotiate instead) prints the route for how it's billed (`billedVia`), the paid-through date, the yearly saving, a target price, the user's leverage, and filled-in scripts: a chat or phone line, a written cancellation email, and a dispute note for a charge after cancelling. Without code, build the same from the fields. Fill in what you know; leave `[your account email]`-style blanks for the user. Ask first only "cancel, or keep it if it gets cheaper?" when they didn't say.

## Retention offers: how to ask

Many services have a better price than the one on the bill, and they show it when the customer is leaving. Tactics, in order:
1. **Know the walk-away price** before asking: the kit's target is about 40% off, or the lowest price they ever paid if lower. Below it they keep the service; above it they cancel.
2. **Use the cancel flow, not the help page.** Online, start cancelling and read every screen before the last one; offers (a cheaper month, a pause, a lower tier) appear there. On chat or phone, say "cancel" early: that routes to the retention team.
3. **Give a real reason in one sentence**: the price, a hike, a cheaper rival (`competitor`), or not using it enough. Mention tenure (`since`) if it's long. Never invent a competitor quote.
4. **Ask once more**, then stop: "Is there anything else, a pause or a smaller plan?" If no, cancel as planned. The user must be fine with cancelling, or there's no leverage.
5. **Timing**: a few days before renewal, never after it charged. Offers are often better after a price hike.

Where offers are common: satellite radio, newspapers and magazines (often a fraction of list price for 6 to 12 months), gyms (a freeze or lower tier), internet, mobile and TV (a competitor's quote is the lever; ask for the "loyalty" or "retention" department), streaming (a pause or the ad tier more often than a discount), software (a yearly plan or education discount).

**An accepted offer** goes in `offer`: `{"amount": 4.00, "ends": "2027-01-05", "note": "retention, 6 months"}`, with `amount` kept as the normal price. The review counts the discounted price, warns 30 days before it ends ("ask again or cancel"), and the calendar file gets an event on the end date. Ask the service how long the offer lasts if they didn't say; if unknown, note it and check on the next statement.

## With a browser tool (Claude in Chrome, the built-in browser)

If the user asks Claude to do it: open the account or subscription page, walk the cancel flow, and stop on the final confirmation screen. Show the user what it says (end date, any fee, any offer) and wait for their "yes" before the last click. Skip "tell us why" surveys or pick "Other". Decline upsells. If a login page appears, ask the user to sign in themselves.

## Afterwards

Set `status: "cancelling"` and keep `nextRenewal` as the paid-through date; the script turns it into `cancelled` once that date passes. Suggest the user keep the confirmation email, and on the next check after that date, look for a charge that shouldn't be there (the `renewed` list). A charge after cancelling is worth disputing with the service first, then with the card issuer.

Bills that aren't subscriptions (phone, internet, insurance) rarely cancel cleanly mid-contract: for those, the useful move is usually a cheaper plan or a competitor quote to negotiate with. Give the user the facts (current price, how long they've been a customer, a competing offer if they have one) and a short script; don't call or chat on their behalf.
