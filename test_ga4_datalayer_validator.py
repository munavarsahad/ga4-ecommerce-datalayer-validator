"""Unit tests for ga4_datalayer_validator.py. Run: python3 -m unittest -v"""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import ga4_datalayer_validator as v

HERE = os.path.dirname(os.path.abspath(__file__))
VALID = os.path.join(HERE, "fixtures", "valid_events.json")
BROKEN = os.path.join(HERE, "fixtures", "broken_events.json")


def run_cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = v.main(list(args))
    return code, out.getvalue(), err.getvalue()


def messages(findings, level=None):
    return [f.message for f in findings if level is None or f.level == level]


def purchase(**overrides):
    eco = {
        "transaction_id": "DXB-900001",
        "currency": "AED",
        "value": 265.00,
        "items": [
            {"item_id": "BTY-SER-030", "item_name": "Vitamin C Serum 30ml", "price": 145.00, "quantity": 1},
            {"item_id": "BTY-CRM-050", "item_name": "Hydrating Night Cream 50ml", "price": 120.00, "quantity": 1},
        ],
    }
    eco.update(overrides)
    return {"event": "purchase", "ecommerce": eco}


class FixtureTests(unittest.TestCase):
    def test_valid_fixture_has_no_findings(self):
        findings, checked, skipped = v.validate(v.load_events(VALID))
        self.assertEqual(findings, [])
        self.assertEqual(checked, 8)
        self.assertEqual(skipped, 7)

    def test_valid_fixture_cli_exit_zero_even_strict(self):
        code, out, _ = run_cli(VALID)
        self.assertEqual(code, 0)
        self.assertIn("result: PASS", out)
        code, _, _ = run_cli(VALID, "--strict")
        self.assertEqual(code, 0)

    def test_broken_fixture_reports_expected_errors(self):
        findings, _, _ = v.validate(v.load_events(BROKEN))
        errors = messages(findings, "error")
        self.assertTrue(any("purchase is missing transaction_id" in m for m in errors))
        self.assertEqual(sum("duplicate transaction_id 'DXB-100310'" in m for m in errors), 2)
        self.assertTrue(any("'DHS' is not an active ISO 4217 code" in m for m in errors))
        self.assertTrue(any("items array is empty" in m for m in errors))
        self.assertTrue(any("quantity must be greater than 0" in m for m in errors))
        code, _, _ = run_cli(BROKEN)
        self.assertEqual(code, 1)


class EventChecks(unittest.TestCase):
    def test_flat_gtag_shape_is_supported(self):
        flat = {
            "event": "purchase",
            "transaction_id": "AUH-900002",
            "currency": "AED",
            "value": 178.50,
            "items": [{"item_id": "RTL-OUD-012", "item_name": "Oud Eau de Parfum 50ml", "price": 178.50, "quantity": 1}],
        }
        findings, checked, _ = v.validate([flat])
        self.assertEqual(checked, 1)
        self.assertEqual(findings, [])

    def test_gcc_and_other_currencies_accepted(self):
        for code in ("AED", "SAR", "USD", "KWD", "QAR", "OMR", "BHD", "EUR", "GBP"):
            findings, _, _ = v.validate([purchase(currency=code)])
            self.assertEqual(messages(findings, "error"), [], code)

    def test_invalid_currency_rejected(self):
        for code in ("DHS", "AE", "DIRHAM", "XYZ"):
            findings, _, _ = v.validate([purchase(currency=code)])
            self.assertTrue(messages(findings, "error"), code)

    def test_lowercase_currency_is_warning(self):
        findings, _, _ = v.validate([purchase(currency="aed")])
        self.assertEqual(messages(findings, "error"), [])
        self.assertTrue(any("uppercase" in m for m in messages(findings, "warning")))

    def test_missing_currency_on_purchase_is_error(self):
        ev = purchase()
        del ev["ecommerce"]["currency"]
        findings, _, _ = v.validate([ev])
        self.assertIn("missing currency", messages(findings, "error"))

    def test_missing_items_on_add_to_cart_is_error(self):
        findings, _, _ = v.validate([{"event": "add_to_cart", "ecommerce": {"currency": "AED", "value": 10}}])
        self.assertIn("missing items array", messages(findings, "error"))

    def test_item_without_id_and_name_is_error(self):
        ev = purchase(items=[{"price": 265.00, "quantity": 1}])
        findings, _, _ = v.validate([ev])
        self.assertTrue(any("neither item_id nor item_name" in m for m in messages(findings, "error")))

    def test_value_mismatch_is_warning(self):
        findings, _, _ = v.validate([purchase(value=300.00)])
        self.assertEqual(messages(findings, "error"), [])
        self.assertTrue(any("does not match the sum of price x quantity" in m for m in messages(findings, "warning")))

    def test_quantity_multiplies_price(self):
        ev = purchase(value=240.00, items=[{"item_id": "BTY-MST-100", "item_name": "Rose Face Mist 100ml", "price": 80.00, "quantity": 3}])
        findings, _, _ = v.validate([ev])
        self.assertEqual(findings, [])

    def test_three_decimal_currency_tolerance(self):
        ev = purchase(currency="KWD", value=12.345, items=[{"item_id": "RTL-BKL-001", "item_name": "Bakhoor", "price": 4.115, "quantity": 3}])
        findings, _, _ = v.validate([ev])
        self.assertEqual(findings, [])

    def test_missing_transaction_id_on_purchase(self):
        ev = purchase()
        del ev["ecommerce"]["transaction_id"]
        findings, _, _ = v.validate([ev])
        self.assertIn("purchase is missing transaction_id", messages(findings, "error"))

    def test_duplicate_transaction_id_across_shapes(self):
        flat = {
            "event": "purchase",
            "transaction_id": "DXB-900001",
            "currency": "AED",
            "value": 265.00,
            "items": [{"item_id": "BTY-SER-030", "item_name": "Vitamin C Serum 30ml", "price": 265.00, "quantity": 1}],
        }
        findings, _, _ = v.validate([purchase(), {"ecommerce": None}, flat])
        dups = [f for f in findings if "duplicate transaction_id" in f.message]
        self.assertEqual(sorted(f.index for f in dups), [0, 2])

    def test_refund_does_not_count_as_duplicate_purchase(self):
        refund = purchase()
        refund["event"] = "refund"
        findings, _, _ = v.validate([purchase(), refund])
        self.assertFalse(any("duplicate" in f.message for f in findings))

    def test_missing_event_name(self):
        findings, _, _ = v.validate([{"ecommerce": {"currency": "AED", "items": []}}])
        self.assertIn("missing event name", messages(findings, "error"))


class CliTests(unittest.TestCase):
    def write(self, data):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            if isinstance(data, str):
                fh.write(data)
            else:
                json.dump(data, fh)
        self.addCleanup(os.remove, path)
        return path

    def test_strict_turns_warnings_into_failure(self):
        path = self.write([purchase(currency="aed")])
        code, _, _ = run_cli(path)
        self.assertEqual(code, 0)
        code, out, _ = run_cli(path, "--strict")
        self.assertEqual(code, 1)
        self.assertIn("strict mode", out)

    def test_json_output_is_valid_json(self):
        code, out, _ = run_cli(BROKEN, "--json")
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertFalse(data["passed"])
        self.assertEqual(data["errors"], sum(1 for f in data["findings"] if f["level"] == "error"))
        self.assertGreater(data["errors"], 0)

    def test_events_wrapper_object(self):
        path = self.write({"events": [purchase()]})
        code, _, _ = run_cli(path)
        self.assertEqual(code, 0)

    def test_bad_input_exit_code_two(self):
        code, _, err = run_cli(os.path.join(HERE, "does-not-exist.json"))
        self.assertEqual(code, 2)
        self.assertIn("file not found", err)
        code, _, err = run_cli(self.write("{not json"))
        self.assertEqual(code, 2)
        code, _, err = run_cli(self.write({"hello": "world"}))
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
