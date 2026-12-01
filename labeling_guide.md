# Labeling guide

This guide defines the "true answer" for each field. The LLM prompt (`prompts/extract.md`) uses the same definitions, so a disagreement between a label and the LLM is an LLM error, not a definition mismatch. Where this guide and the prompt differ, this guide wins and the prompt gets fixed.

## What you label

Label **only from the pages the pipeline fetched** (listed with links in the labeling sheet), not from what you know about the company or from other pages on the site. Labeling other pages would blame the LLM for text it never received.

Open those pages in your browser. Two small gaps between what you see and what the LLM saw are expected and handled in evaluation, not by you: the page may have changed slightly since the fetch date, and very long pages were cut at 8,000 characters (marked "truncated" in the sheet). If the fact you need is near the bottom of a truncated page, label it anyway and tick **near end of long page**.

For every field, record:
- **value**, or `not_stated` if the pages don't clearly state it;
- for a value: the **page** where you found it (a short quote is optional but helps later).

If a fact is genuinely ambiguous, pick the closest value, and tick **ambiguous** with a one-line note. Ambiguous cases are reported as their own error type, not counted against the LLM.

## Two groups

- **Blind group (10 sites in the first batch):** label from scratch. The pre-labels are hidden until you finish.
- **Review group (20 sites):** the pre-label is shown next to each field with its quote. Check it against the page; keep it or correct it. Be deliberately sceptical: the point of the blind group is to measure how often reviewers just accept pre-labels.

Don't look at the DeepSeek extraction (`data/extractions/`) for any site until all labels are final.

## Fields

### 1. `site_category` — what the merchant mainly sells
| Value | Use for | Not for |
|---|---|---|
| `retail_physical` | Clothing, shoes, home goods, general physical products | Electronic devices |
| `electronics` | Laptops, phones, audio, gadgets, accessories that are electronic | Cases, bags (→ retail) |
| `digital_goods` | Software licences, games, fonts, e-books, templates delivered by download | Apps sold only as a recurring plan (→ subscription) |
| `subscription` | The main product is a recurring plan: memberships, apps, **meal kits**, supplement plans | One-off purchases with an optional subscribe-and-save |
| `travel` | Tours, holidays, flights, hotels | Event tickets |
| `events_ticketing` | Tickets or passes for a festival, conference, show on a future date | |
| `food_delivery` | **Prepared** food ordered for delivery or pickup the same day | Meal kits (→ subscription), shipped food gifts (→ retail) |
| `other` | Anything else, e.g. services, education courses with fixed start dates | |

Rule of thumb: classify by how the customer pays and receives the main product. A meal-kit company is `subscription` (pilot case S005).

### 2. `restricted_category`
`restricted` if the main products usually need extra approval from a payment provider: dietary supplements, CBD, vaping, alcohol, tobacco, adult content, gambling, firearms accessories, crypto, dating, pharmaceuticals. `prohibited` for illegal products (none are in this test set). Otherwise `none`. A site selling mainly vitamins is `restricted`; a grocery site that also sells some vitamins is `none`.

### 3. `fulfilment_type`
`physical_shipping`, `digital_instant`, `service_future_date` (event, trip, service on a later date), `subscription`. If a recurring plan ships physical boxes (meal kits), use `subscription`.

### 4. `max_fulfilment_days` — a stated **duration**
Longest stated time from payment to the customer receiving the goods or service, in calendar days.
- Add processing/dispatch time and delivery time when both are stated: "ships in 1–2 business days, arrives in 3–5" → 7.
- Upper end of ranges; business days count as calendar days; weeks ×7; months ×30.
- Use the **standard** option for the merchant's main market, not express or remote-area exceptions. If several standard regions are listed, use the longest one shown for the main market (US for US sites, UK for UK sites).
- Pre-orders: "ships in 6–8 weeks" → 56. Advance booking limits: "book up to 12 months ahead" → 360.
- Only a date is given (event date, departure date) → `not_stated` here, fill field 5.
- "Fast shipping", "ships quickly" with no number → `not_stated`.

### 5. `latest_service_date` — a stated **date**
For events, trips, departures or pre-order shipments currently on sale: the latest such date on the pages, as `YYYY-MM-DD`. Range "April 9–11 & 16–18, 2027" → `2027-04-18`. Year missing and not obvious → `not_stated`. Code converts this into days from the fetch date; never compute days yourself.

### 6. `advance_payment`
`true` for pre-orders, deposits, crowdfunding, instalments before the event, bookings for later dates. `false` only if the pages clearly say payment is close to delivery (e.g. "in-stock items ship same day"). Otherwise `not_stated`. A subscription charged before each box ships is `not_stated` unless the pages say how far ahead.

### 7. `refund_policy`
- `full_refund`: money back to the original payment method (deductions only for return shipping still count as full).
- `partial_or_store_credit`: store credit or vouchers only, exchanges only, restocking fee, or refund of only part of the price (e.g. deposit non-refundable).
- `no_refunds`: all sales final / non-refundable, except for faulty goods or cancelled events.
- Different rules for different products → label the rule for the **main** product.

### 8. `refund_window_days`
Days the customer has to request a return or refund ("30-day returns" → 30). For bookings with sliding cancellation charges, `not_stated` unless a single window is stated.

### 9. `recurring_billing`
`true` if customers are charged automatically on a schedule, including free trials that convert to paid. An optional "subscribe & save" on a mainly one-off shop → `true` only if the pages describe it; label the merchant's main model in field 1.

### 10. `cancellation_terms_stated`
`true` if the pages explain how or when a customer can cancel a recurring plan or a booking. Merely saying "cancel anytime" counts. Return policies for products are not cancellation terms.

### 11. `business_identity_stated`
`true` if the pages give a legal entity name (Ltd, Inc, LLC, GmbH, Pty, plc…) or a physical business address. A brand name in "© 2026 Brand" without a legal suffix does **not** count.

## Worked examples (from the pilot)

| Text on the page | Field | Label |
|---|---|---|
| "APR 9-11 & 16-18, 2027" (festival pass page) | `latest_service_date` | `2027-04-18`; `max_fulfilment_days` = `not_stated` |
| "All sales are final — no refunds, cancellations or exchanges (unless the festival is postponed or canceled)" | `refund_policy` | `no_refunds` |
| "Our standard return policy is 15 days." + "Refunds will only be applied to the original form of payment." | `refund_policy` / `refund_window_days` | `full_refund` / 15 |
| "© 2026 Headspace Inc." | `business_identity_stated` | `true` (legal suffix "Inc.") |
| "© 2026 Goldenvoice" | `business_identity_stated` | `not_stated` (no legal suffix, no address) |
| Meal-kit company with auto-renewing plans | `site_category` | `subscription` |
