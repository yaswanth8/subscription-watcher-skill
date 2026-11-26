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
3. **Hard-to-cancel services** (gyms, some newspapers, satellite TV): the help page often says "call" or "visit". Give the number and hours from the official page, and offer a two-line script: "I'd like to cancel my membership effective at the end of this billing period. Please confirm the cancellation date and that no further charges will be made." In the US, many states and the FTC's rules let people cancel the same way they signed up; mention it only if the user is being stonewalled.

## Before they cancel, say in one line each (only what applies)

- **Paid-through date**: access usually continues until the next renewal; cancelling early rarely refunds.
- **Yearly plans**: some refund pro-rata in the first weeks; say "ask for a pro-rata refund" if the renewal was within about 30 days.
- **What's lost**: saved data, playlists, cloud files, loyalty or price-lock ("grandfathered") rates that won't come back.
- **Cheaper alternatives** worth a sentence: an ad-supported or basic tier, an annual plan if they're keeping it anyway (often ~15–20% cheaper), a family or student plan they qualify for, or a bundle they already pay for (a phone or card perk that includes the same service). Don't push; one line.

## Retention offers

Many services offer a discount at the "are you sure?" step or when asked in chat. If the user would keep it at a lower price, suggest they start the cancel flow and look for the offer, or ask support: "I'm planning to cancel because of the price. Is there a discount or cheaper plan you can offer?" Record any accepted offer as a new price in `priceHistory`, with a note of when it expires (`notes: "50% off until 2027-03-01"`), and set a reminder for that date.

## With a browser tool (Claude in Chrome, the built-in browser)

If the user asks Claude to do it: open the account or subscription page, walk the cancel flow, and stop on the final confirmation screen. Show the user what it says (end date, any fee, any offer) and wait for their "yes" before the last click. Skip "tell us why" surveys or pick "Other". Decline upsells. If a login page appears, ask the user to sign in themselves.

## Afterwards

Set `status: "cancelling"` and keep `nextRenewal` as the paid-through date; the script turns it into `cancelled` once that date passes. Suggest the user keep the confirmation email, and on the next check after that date, look for a charge that shouldn't be there (the `renewed` list). A charge after cancelling is worth disputing with the service first, then with the card issuer.

Bills that aren't subscriptions (phone, internet, insurance) rarely cancel cleanly mid-contract: for those, the useful move is usually a cheaper plan or a competitor quote to negotiate with. Give the user the facts (current price, how long they've been a customer, a competing offer if they have one) and a short script; don't call or chat on their behalf.
