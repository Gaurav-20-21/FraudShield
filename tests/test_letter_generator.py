"""Tests for editable bank complaint letters and in-memory PDF output."""

import importlib.util
import unittest
from unittest.mock import patch

import services.letter_generator as letters
from services.letter_generator import (
    LetterInputError,
    LetterPdfDependencyError,
    generate_complaint_letter,
    generate_complaint_pdf,
    generate_pdf_from_text,
)


REPORTLAB_AVAILABLE = importlib.util.find_spec("reportlab") is not None


class LetterGeneratorTests(unittest.TestCase):
    def setUp(self):
        self.details = {
            "customer_name": "Asha Rao",
            "bank_name": "Example Bank",
            "masked_account": "1234567890123456",
            "transaction_date": "24 December 2026, 10:35 IST",
            "amount": "12500.50",
            "utr_id": "UTR-ABC-98765",
            "incident_summary": "I noticed a transaction I did not authorise on my account.",
            "contact_details": "asha@example.test | +91 90000 00000",
        }

    def test_letter_uses_existing_template_and_requests_required_actions(self):
        letter = generate_complaint_letter(self.details)
        self.assertIn("Subject: Complaint Regarding Unauthorized Financial Transaction", letter)
        self.assertIn("I, Asha Rao", letter)
        self.assertIn("Example Bank", letter)
        self.assertIn("INR 12,500.50", letter)
        self.assertIn("UTR-ABC-98765", letter)
        self.assertIn("I noticed a transaction I did not authorise", letter)
        self.assertIn("register this report as a complaint", letter)
        self.assertIn("Immediately investigate", letter)
        self.assertIn("secure my affected bank account", letter)
        self.assertIn("complaint reference number", letter)
        self.assertIn("applicable RBI customer-protection rules", letter)
        self.assertIn("asha@example.test", letter)

    def test_account_number_is_always_masked(self):
        letter = generate_complaint_letter(self.details)
        self.assertIn("************3456", letter)
        self.assertNotIn("1234567890123456", letter)

        already_masked = dict(self.details, masked_account="XXXX XXXX 3456")
        masked_letter = generate_complaint_letter(already_masked)
        self.assertIn("****3456", masked_letter)
        self.assertNotIn("XXXX XXXX 3456", masked_letter)

    def test_full_account_number_repeated_in_incident_is_redacted(self):
        details = dict(
            self.details,
            incident_summary="My account 1234567890123456 shows a debit I did not authorise.",
        )
        letter = generate_complaint_letter(details)
        self.assertNotIn("1234567890123456", letter)
        self.assertIn("account ************3456", letter)

    def test_missing_and_invalid_fields_are_rejected(self):
        for key in (
            "customer_name",
            "bank_name",
            "masked_account",
            "transaction_date",
            "amount",
            "utr_id",
            "incident_summary",
        ):
            with self.subTest(missing=key):
                details = dict(self.details)
                details.pop(key)
                with self.assertRaises(LetterInputError):
                    generate_complaint_letter(details)

        for amount in (0, -1, "NaN", "not money", True):
            with self.subTest(amount=amount):
                with self.assertRaises(LetterInputError):
                    generate_complaint_letter(dict(self.details, amount=amount))

        with self.assertRaises(LetterInputError):
            generate_complaint_letter([("customer_name", "Asha")])

    def test_sensitive_credential_fields_are_rejected_even_when_nested(self):
        for sensitive_key in ("otp", "upi_pin", "ATM PIN", "cvv", "password", "login_secret"):
            with self.subTest(field=sensitive_key):
                details = dict(self.details)
                details["extra"] = {sensitive_key: "sensitive-value"}
                with self.assertRaisesRegex(LetterInputError, "Sensitive authentication fields"):
                    generate_complaint_letter(details)

        # A normal field name containing the letters "pin" must not be a false positive.
        self.assertIn(
            "Subject:",
            generate_complaint_letter(dict(self.details, shipping_address="Example Street")),
        )

    def test_credential_values_in_incident_or_contact_text_are_rejected(self):
        for incident in (
            "OTP: 123456 was entered on the page.",
            "I provided my UPI PIN 4567 to the caller.",
            "My password=supersecret was exposed.",
        ):
            with self.subTest(incident=incident):
                with self.assertRaisesRegex(LetterInputError, "authentication credential"):
                    generate_complaint_letter(dict(self.details, incident_summary=incident))

        with self.assertRaisesRegex(LetterInputError, "Contact details"):
            generate_complaint_letter(dict(self.details, contact_details="OTP: 111222"))

    def test_excessively_long_inputs_are_rejected_without_echoing_content(self):
        with self.assertRaisesRegex(LetterInputError, "customer_name"):
            generate_complaint_letter(dict(self.details, customer_name="A" * 121))
        with self.assertRaisesRegex(LetterInputError, "incident_summary"):
            generate_complaint_letter(dict(self.details, incident_summary="x" * 3001))

    def test_special_characters_remain_in_editable_text_and_are_escaped_for_pdf(self):
        details = dict(
            self.details,
            customer_name="O'Neil & <Customer>",
            bank_name="Bank <North> & Co.",
            incident_summary="I saw <script>alert('x')</script> & a debit I did not authorise.",
        )
        letter = generate_complaint_letter(details)
        self.assertIn("O'Neil & <Customer>", letter)
        self.assertIn("<script>alert('x')</script> &", letter)
        escaped = letters._pdf_paragraph_markup("<script> & 'quoted'")
        self.assertEqual(escaped, "&lt;script&gt; &amp; 'quoted'")
        self.assertNotIn("<script>", escaped)

    def test_pdf_uses_the_same_editable_text(self):
        expected_letter = generate_complaint_letter(self.details)
        with patch.object(letters, "generate_pdf_from_text", return_value=b"%PDF-test") as render:
            result = generate_complaint_pdf(self.details)
        self.assertEqual(result, b"%PDF-test")
        render.assert_called_once_with(expected_letter)

    def test_pdf_generation_returns_bytes_or_a_clear_missing_dependency_error(self):
        if REPORTLAB_AVAILABLE:
            pdf = generate_complaint_pdf(self.details)
            self.assertIsInstance(pdf, bytes)
            self.assertTrue(pdf.startswith(b"%PDF-"))
        else:
            with self.assertRaisesRegex(LetterPdfDependencyError, "ReportLab"):
                generate_complaint_pdf(self.details)

    @unittest.skipUnless(REPORTLAB_AVAILABLE, "ReportLab is not installed in this environment")
    def test_rendered_pdf_has_valid_signature(self):
        pdf = generate_pdf_from_text(generate_complaint_letter(self.details))
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertIn(b"%%EOF", pdf[-2048:])

    def test_pdf_text_validation_blocks_credentials_and_long_edits(self):
        with self.assertRaises(LetterInputError):
            generate_pdf_from_text("Password: abc123")
        with self.assertRaises(LetterInputError):
            generate_pdf_from_text("x" * 12001)

    def test_service_outputs_in_memory_and_exposes_no_file_path(self):
        self.assertNotIn("path", generate_complaint_pdf.__annotations__)
        self.assertEqual(generate_complaint_pdf.__annotations__["return"], "bytes")
        # The PDF renderer's output target is an in-memory buffer, not a path.
        self.assertIn("BytesIO()", __import__("inspect").getsource(generate_pdf_from_text))


if __name__ == "__main__":
    unittest.main()
