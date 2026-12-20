# UAE eCommerce GA4 and Ads Tracking Checklist

A short checklist for online stores in Dubai and the UAE that send eCommerce events to GA4, Meta and Google Ads.

## Before launch or after a theme or app change

- [ ] Place one real test order for each payment method, including buy now, pay later and cash on delivery.
- [ ] Confirm one `purchase` event per order in GA4 DebugView, Meta Events Manager and Google Ads.
- [ ] Save the dataLayer events from the test order and run `python3 ga4_datalayer_validator.py events.json --strict`.

## Currency and value

- [ ] `currency` is `AED` (or the currency the customer paid in), uppercase, ISO 4217.
- [ ] `value` equals the sum of `price x quantity`, and the same VAT rule is used in GA4, Meta and Google Ads.
- [ ] Shipping and VAT are sent in `shipping` and `tax`, not added to `value` on one platform only.
- [ ] Prices and quantities are numbers, not strings.

## Transaction IDs

- [ ] Every `purchase` has a `transaction_id` based on the order ID.
- [ ] The same order ID is used in GA4, Meta and Google Ads.
- [ ] Refreshing the thank-you page or reopening the order status page does not send the purchase again.
- [ ] No order ID appears twice in a GA4 `transaction_id` export.

## Meta Pixel and Conversions API

- [ ] Browser and server events for the same action share the same event name and `event_id`.
- [ ] Deduplication is confirmed in Events Manager.
- [ ] Phone numbers used for matching include the country code (971 for the UAE) and are hashed as required.

## Google Ads and payment redirects

- [ ] Auto-tagging is on and `gclid` survives the return from payment gateways.
- [ ] Payment provider domains are handled so purchases are not credited to them as referrals.
- [ ] Enhanced conversions sends hashed first-party data with the conversion.

## Items

- [ ] Every item has a stable `item_id` (SKU) and an `item_name`.
- [ ] The same SKU is used on product view, add to cart, checkout and purchase.
- [ ] `quantity` is set on every item.

## UTM naming

- [ ] `utm_source` and `utm_medium` are lowercase and use fixed values.
- [ ] Internal links carry no UTMs.
- [ ] Campaign links are built with one shared naming sheet or UTM builder.

## Weekly

- [ ] Compare paid orders in the store with GA4 purchases and ad platform purchases.
- [ ] Check GA4 purchase sources for payment gateway referrals.
- [ ] Scan source and medium rows for spelling and case differences.

---

Checklist by [Munavar Sahad](https://www.munavarsahad.pro), Dubai, UAE.
[GA4 analytics and conversion tracking in Dubai](https://www.munavarsahad.pro/expertise/analytics) · [Free UTM Builder for GA4](https://www.munavarsahad.pro/p/utm-builder)
