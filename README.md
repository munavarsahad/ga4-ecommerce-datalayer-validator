# GA4 eCommerce dataLayer Validator

Zero-dependency Python CLI to validate GA4 eCommerce dataLayer events (`view_item`, `add_to_cart`, `begin_checkout`, `purchase`) for Shopify and WooCommerce stores.

Online stores in Dubai and the UAE often send purchase data to GA4, Meta and Google Ads from several places: the theme, a tag manager, an app, and sometimes the server. Small mistakes in the dataLayer, such as a missing `transaction_id`, a currency code like `DHS`, or a purchase fired twice, make revenue reports disagree with the store's order list. This tool reads a JSON export of your events and lists those problems before they reach your reports.

## Features

- Checks that every entry has an event name.
- Checks the currency is an active ISO 4217 code, including `AED`, `SAR`, `USD` and the other GCC currencies.
- Checks the `items` array and each item's `item_id`, `item_name`, `price` and `quantity`.
- Warns when `value` does not match the sum of `price x quantity` across items.
- Finds `purchase` events with a missing `transaction_id`.
- Finds duplicate `transaction_id` values across `purchase` events.
- Accepts the dataLayer shape (`ecommerce` object) and the flat gtag shape, and skips dataLayer resets (`{"ecommerce": null}`).
- Text or JSON output, and a `--strict` mode that fails on warnings.

## Requirements

Python 3.8 or newer. No packages to install.

## Usage

Export the events you want to check into a JSON file. For example, copy the contents of `window.dataLayer` from the browser console on a product, cart, checkout or thank-you page:

```javascript
copy(JSON.stringify(window.dataLayer, null, 2))
```

Then run:

```bash
python3 ga4_datalayer_validator.py fixtures/valid_events.json
```

```text
fixtures/valid_events.json: 15 events, 8 checked, 7 dataLayer resets skipped
errors: 0  warnings: 0  info: 0
result: PASS
```

A file with problems:

```bash
python3 ga4_datalayer_validator.py fixtures/broken_events.json
```

```text
fixtures/broken_events.json: 9 events, 8 checked, 1 dataLayer resets skipped
  WARNING [1]   view_item       currency 'aed' should be uppercase without spaces
  WARNING [1]   view_item       item 1 price is sent as a string
  ERROR   [2]   add_to_cart     currency 'DHS' is not an active ISO 4217 code
  WARNING [2]   add_to_cart     item 1 has no item_id
  WARNING [3]   begin_checkout  item 2 has no quantity; GA4 counts it as 1
  WARNING [3]   begin_checkout  value 310.00 does not match the sum of price x quantity 298.50 (difference 11.50)
  ERROR   [4]   purchase        purchase is missing transaction_id
  ERROR   [5]   purchase        duplicate transaction_id 'DXB-100310' (also at index 6)
  ERROR   [6]   purchase        duplicate transaction_id 'DXB-100310' (also at index 5)
  ERROR   [7]   purchase        missing currency
  ERROR   [7]   purchase        items array is empty
  ERROR   [8]   Purchase        item 1 quantity must be greater than 0
  WARNING [8]   Purchase        event name 'Purchase' should be lowercase snake_case
  WARNING [8]   Purchase        item 1 has no item_name
  WARNING [8]   Purchase        value is sent as a string
errors: 7  warnings: 8  info: 0
result: FAIL
```

JSON output, for example to store results or read them in another script:

```bash
python3 ga4_datalayer_validator.py fixtures/broken_events.json --json
```

Treat warnings as failures, useful in a pre-launch check:

```bash
python3 ga4_datalayer_validator.py fixtures/valid_events.json --strict
```

## Input format

The file can be a list of events, an object with an `events` list, or a single event object.

```json
[
  { "ecommerce": null },
  {
    "event": "purchase",
    "ecommerce": {
      "transaction_id": "DXB-100241",
      "currency": "AED",
      "value": 265.00,
      "tax": 12.62,
      "shipping": 0.00,
      "items": [
        { "item_id": "BTY-SER-030", "item_name": "Vitamin C Serum 30ml", "price": 145.00, "quantity": 1 },
        { "item_id": "BTY-CRM-050", "item_name": "Hydrating Night Cream 50ml", "price": 120.00, "quantity": 1 }
      ]
    }
  }
]
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | No errors. Warnings are allowed unless `--strict` is used. |
| 1 | Errors found, or warnings found with `--strict`. |
| 2 | Input problem: file not found, invalid JSON, or unexpected structure. |

## Errors and warnings

**Errors**

- Missing event name, or an entry that is not an object.
- Missing currency on an event that has a value or needs one, or a currency that is not an active ISO 4217 code.
- Missing, empty or invalid `items` array on eCommerce events.
- An item with neither `item_id` nor `item_name`.
- A price, quantity or value that is not numeric, a negative price or value, or a quantity of 0 or less.
- `purchase` without `value`, or without `transaction_id`.
- The same `transaction_id` on more than one `purchase`.

**Warnings**

- Lowercase currency codes, or prices, quantities and values sent as strings.
- An item missing `item_id`, `item_name` or `quantity`.
- `value` that does not match the sum of `price x quantity`.
- Event names that are not lowercase snake_case.

## About the value check

GA4 describes `value` as the sum of `price x quantity` for the items. Discounts applied per item should be reflected in `price`. Shipping and tax belong in the `shipping` and `tax` parameters, not in `value`. The check allows a difference of one minor unit (0.01 for AED, 0.001 for KWD, BHD and OMR) for rounding.

## Tests

```bash
python3 -m unittest -v
```

The tests use the sample files in `fixtures/`: a clean set of events from a browsing session to purchase, and a broken set with the common faults.

## Limits

- It checks the events you give it. It does not load pages or read GA4 reports.
- Duplicate detection only covers the events in the file.
- It does not check Meta or Google Ads payloads, consent settings, or tag firing order.

## UAE eCommerce GA4 and Ads tracking checklist

See [CHECKLIST.md](CHECKLIST.md).

## About

Made by [Munavar Sahad](https://www.munavarsahad.pro), an eCommerce, SEO, Digital Marketing & AI Automation Specialist in Dubai, UAE, and a Shopify Development Partner serving businesses across the UAE.

- [eCommerce consultant in Dubai and the UAE](https://www.munavarsahad.pro/p/ecommerce-consultant-uae)
- [GA4 analytics and conversion tracking in Dubai](https://www.munavarsahad.pro/expertise/analytics)
- [Performance marketing in Dubai](https://www.munavarsahad.pro/expertise/marketing)
- [Free UTM Builder for GA4](https://www.munavarsahad.pro/p/utm-builder)

## License

MIT
