"""Content-focused tests for the standalone Golden Hour service."""

import inspect
import json
import io
import unittest
from pathlib import Path
from unittest.mock import patch

import services.emergency_response as emergency
from services.emergency_response import (
    EmergencyResponseDataError,
    generate_emergency_response,
    validate_inputs,
)


class EmergencyResponseTests(unittest.TestCase):
    def response(self, **overrides):
        values = {
            "fraud_type": "phishing",
            "payment_method": "UPI",
            "transaction_datetime": "2027-01-02T12:30:00",
            "bank_category": "commercial_bank",
        }
        values.update(overrides)
        return generate_emergency_response(**values)

    def test_immediate_reporting_instructions_and_order(self):
        result = self.response()
        self.assertEqual([step["step"] for step in result["steps"]], [1, 2, 3, 4, 5])
        self.assertEqual(result["steps"][0]["title"], "Call Your Bank")
        self.assertIn("official", result["steps"][0]["action"])
        self.assertIn("1930", result["steps"][1]["action"])
        self.assertIn("https://cybercrime.gov.in/", result["steps"][1]["action"])
        self.assertIn("does not replace reporting", result["steps"][1]["action"])

    def test_fraud_categories_get_relevant_specific_instructions(self):
        phishing = self.response(fraud_type="phishing")
        takeover = self.response(fraud_type="account takeover")
        self.assertIn("Do not share any further OTP", phishing["steps"][2]["action"])
        self.assertIn("trusted device", takeover["steps"][2]["action"])
        self.assertNotIn("trusted device", phishing["steps"][2]["action"])

    def test_upi_fraud_and_existing_fraud_aliases_normalize(self):
        aliases = {
            "upi fraud": "upi_fraud",
            "phishing scam": "phishing",
            "social engineering": "social_engineering",
            "remote access scam": "remote_access",
            "unauthorised transaction": "unauthorized_transaction",
            "card fraud": "card_fraud",
        }
        for alias, normalized in aliases.items():
            with self.subTest(alias=alias):
                result = self.response(fraud_type=alias)
                self.assertEqual(result["incident"]["fraud_type"], normalized)

    def test_payment_methods_get_specific_steps_without_unrelated_actions(self):
        upi = self.response(payment_method="UPI")
        card = self.response(payment_method="debit card")
        online = self.response(payment_method="net banking")
        wallet = self.response(payment_method="mobile wallet")

        self.assertIn("Secure UPI access", upi["steps"][2]["action"])
        self.assertNotIn("block affected cards", upi["steps"][2]["action"])
        self.assertIn("block or replace the affected debit card", card["steps"][2]["action"])
        self.assertNotIn("Secure UPI access", card["steps"][2]["action"])
        self.assertIn("online banking access", online["steps"][2]["action"])
        self.assertIn("wallet provider", wallet["steps"][2]["action"])

    def test_general_account_security_is_preserved(self):
        action = self.response(payment_method="debit card")["steps"][2]["action"]
        self.assertIn("Change compromised banking and email passwords", action)
        self.assertIn("revoke suspicious sessions", action)
        self.assertIn("two-factor authentication", action)
        self.assertIn("Review recent activity and linked accounts", action)
        self.assertIn("Secure the email account", action)
        self.assertIn("block or replace the affected debit card", action)

    def test_before_cutoff_uses_earlier_guidance_for_known_covered_category(self):
        result = self.response(
            transaction_datetime="2026-12-31T23:59:59", bank_category="commercial_bank"
        )
        guidance = result["rbi_guidance"]
        self.assertEqual(guidance["regime"], "before_2027")
        self.assertEqual(
            guidance["applicable_direction"]["number"],
            "RBI/2017-18/15; DBR.No.Leg.BC.78/09.07.005/2017-18",
        )
        self.assertIn("3 working days", guidance["conditions"][0])
        self.assertIn("4–7 working days", guidance["conditions"][1])
        self.assertIn("Board-approved policy", guidance["conditions"][2])
        self.assertIsNone(guidance["compensation"])

    def test_pre_2027_lab_does_not_apply_2017_circular(self):
        result = self.response(
            transaction_datetime="2026-12-31T12:00:00", bank_category="local_area_bank"
        )
        guidance = result["rbi_guidance"]
        self.assertEqual(guidance["regime"], "before_2027_category_unconfirmed")
        self.assertIsNone(guidance["applicable_direction"])
        self.assertIn("does not list Local Area Banks", guidance["message"])
        self.assertIn("Confirm", guidance["message"])

    def test_pre_2027_unknown_category_does_not_assume_old_rule(self):
        result = self.response(transaction_datetime="2026-12-31T12:00:00", bank_category=None)
        self.assertEqual(result["rbi_guidance"]["regime"], "before_2027_category_unknown")
        self.assertIsNone(result["rbi_guidance"]["applicable_direction"])

    def test_ist_cutoff_immediately_before_and_at_or_after(self):
        before = self.response(transaction_datetime="2026-12-31T23:59:59+05:30")
        at_cutoff = self.response(transaction_datetime="2027-01-01T00:00:00+05:30")
        after = self.response(transaction_datetime="2027-01-01T00:00:01+05:30")
        self.assertEqual(before["rbi_guidance"]["regime"], "before_2027")
        self.assertEqual(at_cutoff["rbi_guidance"]["regime"], "from_2027")
        self.assertEqual(after["rbi_guidance"]["regime"], "from_2027")

    def test_aware_timestamp_is_converted_to_ist_for_cutoff(self):
        # 18:29:59 UTC is one second before midnight in India.
        before = self.response(transaction_datetime="2026-12-31T18:29:59Z")
        # 18:30:00 UTC is exactly midnight in India.
        at_cutoff = self.response(transaction_datetime="2026-12-31T18:30:00Z")
        self.assertEqual(before["rbi_guidance"]["regime"], "before_2027")
        self.assertEqual(at_cutoff["rbi_guidance"]["regime"], "from_2027")
        self.assertEqual(at_cutoff["incident"]["transaction_datetime"], "2027-01-01T00:00:00")

    def test_timezone_free_timestamp_is_documented_and_treated_as_ist(self):
        documentation = " ".join(inspect.getdoc(emergency).split())
        self.assertIn("Naive datetimes are interpreted as India Standard Time (IST)", documentation)
        result = self.response(transaction_datetime="2027-01-01T00:00:00")
        self.assertEqual(result["incident"]["transaction_datetime"], "2027-01-01T00:00:00")
        self.assertEqual(result["rbi_guidance"]["regime"], "from_2027")

    def test_all_five_bank_categories_select_distinct_final_directions(self):
        expected = {
            "commercial_bank": "RBI/2026-27/167",
            "small_finance_bank": "RBI/2026-27/168",
            "payments_bank": "RBI/2026-27/169",
            "local_area_bank": "RBI/2026-27/170",
            "regional_rural_bank": "RBI/2026-27/171",
        }
        for category, number in expected.items():
            with self.subTest(category=category):
                guidance = self.response(bank_category=category)["rbi_guidance"]
                self.assertEqual(guidance["regime"], "from_2027")
                self.assertTrue(guidance["applicable_direction"]["title"].startswith("Reserve Bank of India"))
                self.assertTrue(guidance["applicable_direction"]["number"].startswith(number))

    def test_five_day_rule_distinguishes_liability_causes(self):
        guidance = self.response()["rbi_guidance"]
        self.assertIn("Third-party breach", guidance["conditions"][0])
        self.assertIn("5 calendar days from occurrence", guidance["conditions"][0])
        self.assertIn("after 5 calendar days", guidance["conditions"][0])
        self.assertIn("Bank negligence", guidance["conditions"][1])
        self.assertIn("Customer negligence", guidance["conditions"][2])
        self.assertIn("after the report are borne by the bank", guidance["conditions"][2])

    def test_compensation_is_conditional_and_has_full_limits(self):
        compensation = self.response()["rbi_guidance"]["compensation"]
        self.assertTrue(compensation["conditional"])
        self.assertIn("85% of net loss or ₹25,000", compensation["summary"])
        joined = " ".join(compensation["eligibility"])
        for phrase in ("Bona fide individual", "₹50,000", "customer-negligence compensation category", "bank's policy", "both the bank and 1930", "5 calendar days", "once during the victim's lifetime", "after recoveries"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, joined)

    def test_compensation_requires_an_established_direction_and_is_date_limited(self):
        unknown = self.response(bank_category=None)["rbi_guidance"]
        unsupported = self.response(bank_category="co-operative bank")["rbi_guidance"]
        for guidance in (unknown, unsupported):
            with self.subTest(regime=guidance["regime"]):
                self.assertIsNone(guidance["applicable_direction"])
                self.assertIsNone(guidance["compensation"])
                self.assertIn(
                    "Compensation applicability cannot be determined",
                    " ".join(guidance["conditions"]),
                )

        in_period = self.response(transaction_datetime="2027-12-31T23:59:59")
        anniversary = self.response(transaction_datetime="2028-01-01T12:00:00")
        outside_period = self.response(transaction_datetime="2028-01-02T00:00:00")
        compensation = in_period["rbi_guidance"]["compensation"]
        self.assertIsNotNone(compensation)
        self.assertTrue(compensation["conditional"])
        self.assertIn("bank must assess the claim", compensation["summary"])
        self.assertIn("not guaranteed", compensation["summary"])
        joined = " ".join(compensation["eligibility"])
        self.assertIn("up to one year from the Direction's effective date", joined)
        self.assertIn("Separately", joined)
        self.assertIn("customer-negligence compensation category", joined)
        self.assertIn("all other conditions in the relevant RBI Direction", joined)

        self.assertIsNone(anniversary["rbi_guidance"]["compensation"])
        self.assertIn(
            "does not decide the anniversary-day boundary",
            " ".join(anniversary["rbi_guidance"]["conditions"]),
        )

        self.assertIsNone(outside_period["rbi_guidance"]["compensation"])
        outside_conditions = " ".join(outside_period["rbi_guidance"]["conditions"])
        self.assertIn("up to one year from its effective date", outside_conditions)
        self.assertIn("confirm any boundary question with the bank", outside_conditions)

    def test_unknown_bank_does_not_present_direction_specific_liability_rules_as_universal(self):
        guidance = self.response(bank_category=None)["rbi_guidance"]
        self.assertIsNone(guidance["applicable_direction"])
        self.assertIsNone(guidance["compensation"])
        conditions = " ".join(guidance["conditions"])
        self.assertIn("Report to the bank immediately", conditions)
        self.assertIn("conditional on an applicable RBI Direction covering this institution and transaction", conditions)
        self.assertIn("cannot determine that coverage", conditions)
        self.assertIn("Confirm the applicable Direction", conditions)
        self.assertNotIn("zero liability and reversal apply when reported", conditions)
        self.assertNotIn("Bank-caused negligence or deficiency gives zero liability", conditions)

    def test_compensation_guidance_omits_unconfirmed_category_paragraph_number(self):
        for category in emergency._BANK_CATEGORIES:
            with self.subTest(category=category):
                compensation = self.response(bank_category=category)["rbi_guidance"]["compensation"]
                self.assertNotIn("76N", compensation["summary"])
                self.assertNotIn("76N", " ".join(compensation["eligibility"]))

    def test_unknown_values_get_generic_guidance_without_echoing_user_text(self):
        result = self.response(
            fraud_type="Unrecognized incident token with long details",
            payment_method="internet",
        )
        self.assertTrue(result["valid"])
        action = result["steps"][2]["action"]
        self.assertNotIn("online banking access", action)
        self.assertNotIn("Unrecognized incident token", str(result))
        self.assertIsNone(result["incident"]["fraud_type"])
        self.assertIsNone(result["incident"]["payment_method"])

    def test_date_only_invalid_dates_and_malformed_timestamps_are_rejected(self):
        for timestamp in (
            "2027-01-01",
            "2027-02-30T12:00:00",
            "2027-01-01T25:00:00",
            "2027-01-01T12:00:00+25:00",
            "not-a-date",
            "2027-01-01 12:00:00",
        ):
            with self.subTest(timestamp=timestamp):
                result = self.response(transaction_datetime=timestamp)
                self.assertFalse(result["valid"])
                self.assertIsNone(result["incident"]["transaction_datetime"])
                self.assertEqual(result["rbi_guidance"]["regime"], "undetermined")

    def test_missing_non_string_and_excessively_long_inputs(self):
        missing = generate_emergency_response(None, None, None)
        self.assertFalse(missing["valid"])
        self.assertEqual(len(missing["validation"]["errors"]), 3)
        self.assertEqual(len(missing["steps"]), 5)

        non_string = self.response(fraud_type={"unexpected": "object"}, payment_method=12)
        self.assertFalse(non_string["valid"])
        self.assertIsNone(non_string["incident"]["fraud_type"])
        self.assertIsNone(non_string["incident"]["payment_method"])

        too_long = self.response(fraud_type="x" * 81, payment_method="y" * 41)
        self.assertFalse(too_long["valid"])
        self.assertNotIn("x" * 81, str(too_long))

    def test_response_contract_and_no_credential_collection(self):
        result = self.response()
        self.assertEqual(
            set(result),
            {"valid", "validation", "incident", "steps", "rbi_guidance", "evidence_checklist", "warning"},
        )
        self.assertIsInstance(result["valid"], bool)
        self.assertIsInstance(result["validation"]["errors"], list)
        self.assertIsInstance(result["steps"], list)
        self.assertIsInstance(result["rbi_guidance"]["conditions"], list)
        parameter_names = set(inspect.signature(generate_emergency_response).parameters)
        forbidden_fields = {"otp", "pin", "cvv", "password", "upi_pin"}
        self.assertTrue(parameter_names.isdisjoint(forbidden_fields))
        self.assertIn("Do not share any further OTP, PIN, password, CVV", result["steps"][2]["action"])

    def test_warning_does_not_promise_recovery_refund_or_zero_liability(self):
        warning = self.response()["warning"]
        self.assertIn("No recovery, refund, or zero-liability outcome is guaranteed", warning)

    def test_existing_evidence_checklist_is_loaded(self):
        result = self.response()
        self.assertEqual(result["evidence_checklist"]["title"], "10-Point Interactive Evidence Checklist")
        self.assertEqual(len(result["evidence_checklist"]["items"]), 10)

    def _mock_json_files(self, guide_text=None, checklist_text=None):
        """Patch Path.open so malformed-resource tests do not write files."""
        contents = {
            "golden_hour.json": guide_text,
            "checklist_letter.json": checklist_text,
        }

        def fake_open(path, mode="r", encoding=None, **kwargs):
            content = contents.get(path.name)
            if content is None:
                raise FileNotFoundError(path.name)
            return io.StringIO(content)

        return patch.object(Path, "open", fake_open)

    def _valid_test_resources(self):
        guide = {
            "steps": [
                {"step": 1, "title": "Call Your Bank", "action": "Report to your bank."},
                {"step": 2, "title": "Report the Fraud", "action": "Call 1930."},
                {"step": 3, "title": "Secure Your Accounts", "action": "Change compromised banking and email passwords, block affected cards, secure UPI access, revoke suspicious sessions, and enable two-factor authentication."},
                {"step": 4, "title": "Preserve Evidence", "action": "Save evidence."},
                {"step": 5, "title": "Follow Up", "action": "Follow up with references."},
            ]
        }
        checklist = {"evidence_checklist": {"title": "Evidence", "items": [{"label": "Transaction ID"}]}}
        return guide, checklist

    def test_missing_json_raises_controlled_service_exception(self):
        with self._mock_json_files():
            with self.assertRaisesRegex(EmergencyResponseDataError, "missing"):
                self.response()

    def test_malformed_json_and_wrong_top_level_type_raise_controlled_exception(self):
        guide, checklist = self._valid_test_resources()
        with self._mock_json_files("{bad json", json.dumps(checklist)):
            with self.assertRaisesRegex(EmergencyResponseDataError, "unreadable"):
                self.response()

        with self._mock_json_files(json.dumps([guide]), json.dumps(checklist)):
            with self.assertRaisesRegex(EmergencyResponseDataError, "JSON object"):
                self.response()

    def test_missing_steps_malformed_step_and_non_text_action_raise_controlled_exception(self):
        guide, checklist = self._valid_test_resources()
        malformed_guides = [
            {"steps": None},
            {"steps": guide["steps"][:-1]},
            {"steps": guide["steps"] + ["not an object"]},
            {"steps": guide["steps"] + [dict(guide["steps"][0])]},
            {"steps": [dict(step, action=123) if step["step"] == 3 else step for step in guide["steps"]]},
        ]
        for malformed in malformed_guides:
            with self.subTest(malformed=malformed):
                with self._mock_json_files(json.dumps(malformed), json.dumps(checklist)):
                    with self.assertRaises(EmergencyResponseDataError):
                        self.response()

    def test_malformed_or_missing_checklist_raises_controlled_exception(self):
        guide, checklist = self._valid_test_resources()
        bad_checklists = [
            {"evidence_checklist": {"items": []}},
            {"evidence_checklist": {"items": ["not an object"]}},
            {"evidence_checklist": {"items": [{"label": 7}]}},
            {"evidence_checklist": {"items": [{"label": "  "}]}},
        ]
        for bad_checklist in bad_checklists:
            with self.subTest(bad_checklist=bad_checklist):
                with self._mock_json_files(json.dumps(guide), json.dumps(bad_checklist)):
                    with self.assertRaises(EmergencyResponseDataError):
                        self.response()

        with self._mock_json_files(json.dumps(guide), None):
            with self.assertRaisesRegex(EmergencyResponseDataError, "missing"):
                self.response()


if __name__ == "__main__":
    unittest.main()
