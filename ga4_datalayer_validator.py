#!/usr/bin/env python3
"""Validate GA4 eCommerce dataLayer events for online stores.

Zero dependencies, Python 3.8+.

Accepted input (a JSON file):
  * a list of events:                [ {...}, {...} ]
  * an object with an "events" list: {"events": [ ... ]}
  * an object with one event:        {"event": "purchase", ...}

Each event can use the dataLayer shape, with the parameters inside an
"ecommerce" object, or the flat gtag shape, with the parameters at the top
level:

  {"event": "purchase", "ecommerce": {"transaction_id": "DXB-1", ...}}
  {"event": "purchase", "transaction_id": "DXB-1", ...}

dataLayer resets such as {"ecommerce": null} are skipped.

Exit codes:
  0  no errors (warnings allowed unless --strict)
  1  errors found, or warnings found with --strict
  2  input problem (file missing, not JSON, unexpected structure)
"""

import argparse
import json
import math
import re
import sys

__version__ = "1.0.0"

# Events that should carry an items array.
ITEM_EVENTS = {
    "view_item_list",
    "select_item",
    "view_item",
    "add_to_wishlist",
    "add_to_cart",
    "remove_from_cart",
    "view_cart",
    "begin_checkout",
    "add_shipping_info",
    "add_payment_info",
    "purchase",
    "refund",
}

# Events where GA4 expects a value.
VALUE_EVENTS = {
    "view_item",
    "add_to_cart",
    "remove_from_cart",
    "view_cart",
    "begin_checkout",
    "add_shipping_info",
    "add_payment_info",
    "purchase",
    "refund",
}

# Active ISO 4217 codes (plus a few fund codes that appear in ISO lists).
ISO_4217 = set("""
AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN BZD
CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD
GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT
LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD NGN NIO NOK NPR
NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD SSP
STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES VND VUV WST XAF XCD XOF
XPF YER ZAR ZMW ZWG
""".split())

# Minor units that differ from the usual 2 decimals.
CURRENCY_DECIMALS = {}
for _c in "BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX UYI VND VUV XAF XOF XPF".split():
    CURRENCY_DECIMALS[_c] = 0
for _c in "BHD IQD JOD KWD LYD OMR TND".split():
    CURRENCY_DECIMALS[_c] = 3

PRODUCT_EVENTS_NEED_ID_OR_NAME = True


class Finding:
    def __init__(self, level, index, event, message, transaction_id=None):
        self.level = level
        self.index = index
        self.event = event
        self.message = message
        self.transaction_id = transaction_id

    def as_dict(self):
        d = {
            "level": self.level,
            "index": self.index,
            "event": self.event,
            "message": self.message,
        }
        if self.transaction_id is not None:
            d["transaction_id"] = self.transaction_id
        return d


def is_number(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(value)
    return False


def parse_number(value):
    """Return (number, note). GA4 wants numbers, but many tags send strings."""
    if is_number(value):
        return float(value), None
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        try:
            number = float(text)
        except ValueError:
            return None, "not numeric"
        if not math.isfinite(number):
            return None, "not numeric"
        return number, "sent as a string"
    return None, "not numeric"


def load_events(path):
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        if isinstance(data.get("events"), list):
            data = data["events"]
        elif "event" in data or "ecommerce" in data:
            data = [data]
        else:
            raise ValueError("JSON object has no 'events' list and no 'event' key")
    if not isinstance(data, list):
        raise ValueError("JSON must be a list of events or an object with an 'events' list")
    return data


def event_params(ev):
    """Merge the flat parameters with the ecommerce object (ecommerce wins)."""
    params = {k: v for k, v in ev.items() if k not in ("event", "ecommerce")}
    eco = ev.get("ecommerce")
    if isinstance(eco, dict):
        params.update(eco)
    return params


def check_currency(params, name, add):
    currency = params.get("currency")
    if currency is None or currency == "":
        if "value" in params or name in VALUE_EVENTS:
            add("error", "missing currency")
        return None
    if not isinstance(currency, str):
        add("error", "currency must be a string such as AED")
        return None
    code = currency.strip()
    if code != currency or code != code.upper():
        add("warning", "currency '%s' should be uppercase without spaces" % currency)
        code = code.upper()
    if not re.fullmatch(r"[A-Z]{3}", code):
        add("error", "currency '%s' is not a 3-letter ISO 4217 code" % currency)
        return None
    if code not in ISO_4217:
        add("error", "currency '%s' is not an active ISO 4217 code" % currency)
        return None
    return code


def check_items(params, name, add):
    items = params.get("items")
    if items is None:
        if name in ITEM_EVENTS:
            add("error", "missing items array")
        return None
    if not isinstance(items, list):
        add("error", "items must be an array")
        return None
    if not items:
        add("error", "items array is empty")
        return None

    total = 0.0
    total_known = True
    for pos, item in enumerate(items, start=1):
        label = "item %d" % pos
        if not isinstance(item, dict):
            add("error", "%s is not an object" % label)
            total_known = False
            continue
        item_id = item.get("item_id")
        item_name = item.get("item_name")
        has_id = isinstance(item_id, (str, int)) and str(item_id).strip() != ""
        has_name = isinstance(item_name, str) and item_name.strip() != ""
        if not has_id and not has_name:
            add("error", "%s has neither item_id nor item_name" % label)
        elif not has_id:
            add("warning", "%s has no item_id" % label)
        elif not has_name:
            add("warning", "%s has no item_name" % label)
        if isinstance(item_id, (int, float)) and not isinstance(item_id, bool):
            add("warning", "%s item_id is a number; send it as a string" % label)

        price = None
        if "price" not in item or item.get("price") in (None, ""):
            if name in VALUE_EVENTS:
                add("warning", "%s has no price" % label)
            total_known = False
        else:
            price, note = parse_number(item.get("price"))
            if price is None:
                add("error", "%s price is not numeric" % label)
                total_known = False
            else:
                if note:
                    add("warning", "%s price is %s" % (label, note))
                if price < 0:
                    add("error", "%s price is negative" % label)

        quantity = 1.0
        if "quantity" not in item or item.get("quantity") in (None, ""):
            if name in VALUE_EVENTS:
                add("warning", "%s has no quantity; GA4 counts it as 1" % label)
        else:
            quantity, note = parse_number(item.get("quantity"))
            if quantity is None:
                add("error", "%s quantity is not numeric" % label)
                total_known = False
                quantity = 0.0
            else:
                if note:
                    add("warning", "%s quantity is %s" % (label, note))
                if quantity <= 0:
                    add("error", "%s quantity must be greater than 0" % label)
                elif quantity != int(quantity):
                    add("warning", "%s quantity is not a whole number" % label)

        if price is not None:
            total += price * quantity

    return total if total_known else None


def check_value(params, name, items_total, currency, add):
    if "value" not in params or params.get("value") in (None, ""):
        if name in VALUE_EVENTS:
            add("warning" if name != "purchase" else "error", "missing value")
        return
    value, note = parse_number(params.get("value"))
    if value is None:
        add("error", "value is not numeric")
        return
    if note:
        add("warning", "value is sent as a string")
    if value < 0:
        add("error", "value is negative")
    if items_total is None or name not in VALUE_EVENTS:
        return
    decimals = CURRENCY_DECIMALS.get(currency or "", 2)
    tolerance = 10 ** (-decimals) + 1e-9
    diff = value - items_total
    if abs(diff) > tolerance:
        fmt = "%%.%df" % decimals
        add(
            "warning",
            ("value %s does not match the sum of price x quantity %s (difference %s)")
            % (fmt % value, fmt % items_total, fmt % diff),
        )


def validate(events):
    findings = []
    checked = 0
    skipped = 0
    purchase_ids = {}

    for index, ev in enumerate(events):
        if not isinstance(ev, dict):
            findings.append(Finding("error", index, None, "entry is not an object"))
            continue
        if "event" not in ev and ev.get("ecommerce", "missing") is None:
            skipped += 1  # dataLayer reset: dataLayer.push({ ecommerce: null })
            continue

        name = ev.get("event")
        tid_for_row = None

        def add(level, message, _i=index, _n=name):
            findings.append(Finding(level, _i, _n if isinstance(_n, str) else None, message, tid_for_row))

        if name is None:
            findings.append(Finding("error", index, None, "missing event name"))
            continue
        if not isinstance(name, str) or not name.strip():
            findings.append(Finding("error", index, None, "event name must be a non-empty string"))
            continue
        if name != name.strip() or name != name.lower():
            add("warning", "event name '%s' should be lowercase snake_case" % name)

        eco = ev.get("ecommerce", "missing")
        if eco != "missing" and eco is not None and not isinstance(eco, dict):
            add("error", "ecommerce must be an object")
            continue

        checked += 1
        params = event_params(ev)

        if name not in ITEM_EVENTS and "items" not in params:
            add("info", "not a GA4 eCommerce event with items; only basic checks applied")

        currency = check_currency(params, name, add)
        items_total = check_items(params, name, add)
        check_value(params, name, items_total, currency, add)

        if name in ("purchase", "refund"):
            tid = params.get("transaction_id")
            if tid is None or (isinstance(tid, str) and not tid.strip()):
                if name == "purchase":
                    add("error", "purchase is missing transaction_id")
                else:
                    add("warning", "refund has no transaction_id")
            elif not isinstance(tid, (str, int)) or isinstance(tid, bool):
                add("error", "transaction_id must be a string")
            else:
                tid_text = str(tid).strip()
                tid_for_row = tid_text
                if isinstance(tid, int):
                    add("warning", "transaction_id is a number; send it as a string")
                if tid_text != str(tid):
                    add("warning", "transaction_id has leading or trailing spaces")
                if name == "purchase":
                    purchase_ids.setdefault(tid_text, []).append(index)
                # attach the transaction id to findings already recorded for this event
                for f in findings:
                    if f.index == index and f.transaction_id is None:
                        f.transaction_id = tid_text

    for tid, indexes in purchase_ids.items():
        if len(indexes) > 1:
            for i in indexes:
                others = ", ".join(str(j) for j in indexes if j != i)
                findings.append(
                    Finding(
                        "error",
                        i,
                        "purchase",
                        "duplicate transaction_id '%s' (also at index %s)" % (tid, others),
                        tid,
                    )
                )

    findings.sort(key=lambda f: (f.index, {"error": 0, "warning": 1, "info": 2}[f.level]))
    return findings, checked, skipped


def summarise(findings):
    counts = {"error": 0, "warning": 0, "info": 0}
    for f in findings:
        counts[f.level] += 1
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate GA4 eCommerce dataLayer events stored in a JSON file."
    )
    parser.add_argument("file", help="JSON file with the events")
    parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    args = parser.parse_args(argv)

    try:
        events = load_events(args.file)
    except FileNotFoundError:
        print("error: file not found: %s" % args.file, file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print("error: %s is not valid JSON (%s)" % (args.file, exc), file=sys.stderr)
        return 2
    except (ValueError, OSError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    findings, checked, skipped = validate(events)
    counts = summarise(findings)
    failed = counts["error"] > 0 or (args.strict and counts["warning"] > 0)

    if args.json:
        print(
            json.dumps(
                {
                    "file": args.file,
                    "events_in_file": len(events),
                    "events_checked": checked,
                    "resets_skipped": skipped,
                    "errors": counts["error"],
                    "warnings": counts["warning"],
                    "info": counts["info"],
                    "strict": args.strict,
                    "passed": not failed,
                    "findings": [f.as_dict() for f in findings],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print("%s: %d events, %d checked, %d dataLayer resets skipped"
              % (args.file, len(events), checked, skipped))
        for f in findings:
            where = "[%d]" % f.index
            ev = f.event or "-"
            print("  %-7s %-5s %-15s %s" % (f.level.upper(), where, ev, f.message))
        print("errors: %d  warnings: %d  info: %d" % (counts["error"], counts["warning"], counts["info"]))
        if failed:
            print("result: FAIL" + (" (strict mode)" if args.strict and counts["error"] == 0 else ""))
        else:
            print("result: PASS")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
