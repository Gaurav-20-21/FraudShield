"""Tests for editable bank complaint letters and in-memory PDF output."""

import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader

import services.letter_generator as letters
from services.letter_generator import (
    LetterInputError,
    LetterPdfDependencyError,
    LetterTemplateError,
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

    def extracted_pdf_text(self, pdf_bytes):
        """Extract text from the generated PDF pages, not the input string."""
        reader = PdfReader(io.BytesIO(pdf_bytes))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    def test_letter_uses_existing_template_and_requests_required_actions(self):
        letter = generate_complaint_letter(self.details)
        self.assertIn("Subject: Complaint Regarding Unauthorized Financial Transaction", letter)
        self.assertIn("I, Asha Rao", letter)
        self.assertIn("Example Bank", letter)
        self.assertIn("\u20b912,500.50", letter)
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

    def test_account_number_is_redacted_from_all_user_controlled_letter_fields(self):
        fields = ("customer_name", "bank_name", "incident_summary", "contact_details")
        for field in fields:
            with self.subTest(field=field):
                value = self.details[field]
                details = dict(self.details, **{field: f"{value} 1234567890123456"})
                letter = generate_complaint_letter(details)
                self.assertNotIn("1234567890123456", letter)
                self.assertIn("************3456", letter)

                if REPORTLAB_AVAILABLE:
                    pdf_text = self.extracted_pdf_text(generate_complaint_pdf(details))
                    self.assertNotIn("1234567890123456", pdf_text)
                    self.assertIn("************3456", pdf_text)

    def test_transaction_date_accepts_supported_formats_and_preserves_text(self):
        for transaction_date in (
            "2026-12-24",
            "24/12/2026",
            "24-12-2026",
            "24 December 2026",
            "24 Dec 2026",
            "2026-12-24T10:35:00",
            "2026-12-24T10:35:00+05:30",
            "24 December 2026, 10:35 IST",
        ):
            with self.subTest(transaction_date=transaction_date):
                letter = generate_complaint_letter(dict(self.details, transaction_date=transaction_date))
                self.assertIn(f"occurred on {transaction_date} involving", letter)

    def test_transaction_date_rejects_arbitrary_and_impossible_dates(self):
        for transaction_date in ("tomorrow", "2026-02-30", "2026/30/02", "2026-13-01"):
            with self.subTest(transaction_date=transaction_date):
                with self.assertRaises(LetterInputError):
                    generate_complaint_letter(dict(self.details, transaction_date=transaction_date))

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

    def test_credential_assignment_variants_are_rejected_in_details_and_direct_pdf(self):
        credential_examples = (
            "Password is: abc123",
            "Password is, abc123",
            "OTP is: 123456",
            "UPI PIN: 4567",
            "CVV: 123",
            "O.T.P. is 123456",
            "pAss-word: abc123",
            "U P I P I N - 4567",
            "C.V.V = 123",
        )
        for credential in credential_examples:
            with self.subTest(credential=credential):
                with self.assertRaises(LetterInputError):
                    generate_complaint_letter(dict(self.details, incident_summary=credential))
                with self.assertRaises(LetterInputError):
                    generate_pdf_from_text(f"Incident detail: {credential}")
        with self.assertRaises(LetterInputError):
            generate_complaint_letter(dict(self.details, customer_name="OTP is 123456"))

    def test_one_and_two_character_credentials_are_rejected_from_both_outputs(self):
        credential_examples = (
            "Password: ab",
            "Password: x",
            "PIN: 12",
            "OTP: 12",
            "CVV: 12",
            "UPI PIN: a",
            "OTP is: 1",
            "CVV equals, 7",
            "Secret: x",
            "Credential: a",
            "Security code: 1",
        )
        for credential in credential_examples:
            with self.subTest(credential=credential):
                with self.assertRaises(LetterInputError):
                    generate_complaint_letter(
                        dict(self.details, incident_summary=f"Please record {credential}")
                    )
                with self.assertRaises(LetterInputError):
                    generate_pdf_from_text(credential)

    def test_ordinary_mentions_of_credential_labels_without_values_are_allowed(self):
        prose = "Please reset your password before calling; I do not have my PIN with me."
        letter = generate_complaint_letter(dict(self.details, incident_summary=prose))
        self.assertIn(prose, letter)
        pdf_text = self.extracted_pdf_text(generate_pdf_from_text(prose))
        self.assertIn("password", pdf_text.lower())
        self.assertIn("pin", pdf_text.lower())

    def test_invisible_characters_cannot_split_credential_labels(self):
        for credential in (
            "Pass\u200bword is: abc123",
            "O\u202eTP is: 123456",
            "P\u034Fassword is: abc123",
            "O\u034FTP is: 123456",
        ):
            with self.subTest(credential=credential):
                with self.assertRaises(LetterInputError):
                    generate_complaint_letter(dict(self.details, incident_summary=credential))
                with self.assertRaises(LetterInputError):
                    generate_pdf_from_text(credential)

    def test_comma_password_bypass_is_rejected_in_both_pdf_entry_paths(self):
        credential = "Password is, abc123"
        with self.assertRaises(LetterInputError):
            generate_complaint_letter(dict(self.details, incident_summary=credential))
        with self.assertRaises(LetterInputError):
            generate_pdf_from_text(credential)

    def test_invisible_account_label_and_digit_separators_are_masked_in_pdf(self):
        cases = (
            "Account\u034F number: 1234567",
            "Account number: 1234\u034F5678",
            "Account number: 123\u200B4567",
            "A/C No. 1234 (5678)",
        )
        for incident in cases:
            with self.subTest(incident=incident):
                details = dict(self.details, incident_summary=incident)
                letter = generate_complaint_letter(details)
                self.assertNotIn("1234567", letter)
                self.assertNotIn("12345678", letter)
                self.assertIn("****", letter)
                pdf_text = self.extracted_pdf_text(generate_complaint_pdf(details))
                self.assertNotIn("1234567", pdf_text)
                self.assertNotIn("12345678", pdf_text)
                self.assertIn("****", pdf_text)

                direct_text = f"Contact: Account number: {incident.split(':', 1)[-1]}"
                direct_pdf_text = self.extracted_pdf_text(generate_pdf_from_text(direct_text))
                self.assertNotIn("1234567", direct_pdf_text)
                self.assertNotIn("12345678", direct_pdf_text)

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
        with self.assertRaises(LetterInputError):
            generate_pdf_from_text(None)

    def test_direct_pdf_masks_account_numbers_and_removes_controls(self):
        direct_text = (
            "Subject: Complaint\nAccount number: 1234567890123456\n"
            "Incident: unusual debit\x00 reviewed\x7f."
        )
        safe_text = letters._validate_letter_text(direct_text)
        self.assertNotIn("1234567890123456", safe_text)
        self.assertIn("************3456", safe_text)
        self.assertNotIn("\x00", safe_text)
        self.assertNotIn("\x7f", safe_text)
        pdf = generate_pdf_from_text(direct_text)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        pdf_text = self.extracted_pdf_text(pdf)
        self.assertNotIn("1234567890123456", pdf_text)
        self.assertIn("************3456", pdf_text)
        self.assertNotIn("\x00", pdf_text)

    def test_short_and_parenthesized_account_numbers_are_masked_in_letter_and_pdf(self):
        cases = (
            ("Account number: 1234567", "****4567"),
            ("A/C No. 1234 (5678)", "****5678"),
        )
        for text, masked in cases:
            with self.subTest(text=text):
                letter = generate_complaint_letter(
                    dict(self.details, incident_summary=f"Please check {text}.")
                )
                self.assertNotIn("1234567", letter)
                self.assertNotIn("1234 (5678)", letter)
                self.assertIn(masked, letter)

                pdf = generate_pdf_from_text(text)
                pdf_text = self.extracted_pdf_text(pdf)
                self.assertNotIn("1234567", pdf_text)
                self.assertNotIn("1234 (5678)", pdf_text)
                self.assertIn(masked, pdf_text)

    def test_context_labeled_accounts_in_contact_and_incident_are_masked(self):
        for field in ("contact_details", "incident_summary"):
            with self.subTest(field=field):
                details = dict(self.details)
                details[field] = f"{details[field]} Account number: 1234 (5678)"
                letter = generate_complaint_letter(details)
                self.assertNotIn("1234 (5678)", letter)
                self.assertIn("****5678", letter)

                pdf_text = self.extracted_pdf_text(generate_complaint_pdf(details))
                self.assertNotIn("1234 (5678)", pdf_text)
                self.assertIn("****5678", pdf_text)

    def test_pdf_preserves_long_amounts_and_utr_numbers(self):
        source_text = "INR 10,000,000.00\nUTR 123456789012"
        safe_text = letters._validate_letter_text(source_text)
        self.assertEqual(safe_text, source_text)

        pdf_text = self.extracted_pdf_text(generate_pdf_from_text(source_text))
        self.assertIn("10,000,000.00", pdf_text)
        self.assertIn("123456789012", pdf_text)

        details = dict(self.details, utr_id="123456789012")
        letter = generate_complaint_letter(details)
        self.assertIn("Transaction Reference Number (UTR): 123456789012", letter)
        generated_pdf_text = self.extracted_pdf_text(generate_complaint_pdf(details))
        self.assertIn("123456789012", generated_pdf_text)

    def test_format_controls_are_removed_but_multilingual_text_is_preserved(self):
        source_text = "\u202eहिंदी café\u200b שלום"
        safe_text = letters._validate_letter_text(source_text)
        self.assertNotIn("\u202e", safe_text)
        self.assertNotIn("\u200b", safe_text)
        self.assertIn("हिंदी café שלום", safe_text)
        # A combining accent is retained in user-visible output even though
        # combining marks are ignored in the security-only matching view.
        decomposed = letters._validate_letter_text("Cafe\u0301 हिंदी")
        self.assertIn("Cafe\u0301 हिंदी", decomposed)
        invisible_label = "P\u034Fassword: abc123"
        security_text, _ = letters._security_view(invisible_label)
        self.assertEqual(security_text, "Password: abc123")

    def test_rendered_pdf_handles_hindi_marathi_hebrew_english_and_rupee_together(self):
        source_text = "English café; Hindi: हिंदी, क्षेत्र; Marathi: मराठी, प्राप्ती; Hebrew: שלום; Amount: ₹25,000"
        pdf = generate_pdf_from_text(source_text)
        extracted_text = self.extracted_pdf_text(pdf)
        for expected in ("English", "café", "Hindi:", "Marathi:", "Hebrew:", "Amount:", "₹25,000"):
            with self.subTest(expected=expected):
                self.assertIn(expected, extracted_text)

        page = PdfReader(io.BytesIO(pdf)).pages[0]
        embedded_fonts = []
        for font_reference in page["/Resources"]["/Font"].get_object().values():
            font = font_reference.get_object()
            descriptor_reference = font.get("/FontDescriptor")
            if descriptor_reference:
                descriptor = descriptor_reference.get_object()
                if descriptor.get("/FontFile2"):
                    embedded_fonts.append(str(font.get("/BaseFont")))
        self.assertTrue(any("NotoSansDevanagari" in name for name in embedded_fonts))
        self.assertTrue(any("NotoSansHebrew" in name for name in embedded_fonts))
        self.assertTrue(any("Vera" in name for name in embedded_fonts))

    def test_rendered_pdf_extracts_latin_hebrew_and_decomposed_accent_text(self):
        source_text = "English café; decomposed Cafe\u0301; שלום"
        extracted_text = self.extracted_pdf_text(generate_pdf_from_text(source_text))
        for expected in ("English", "café", "Café", "שלום"):
            with self.subTest(expected=expected):
                self.assertIn(expected, extracted_text)

    def test_mixed_script_labels_and_punctuation_share_pdf_lines(self):
        source_text = "Hindi: हिंदी, क्षेत्र; Marathi: मराठी, प्राप्ती."
        pdf = generate_pdf_from_text(source_text)
        page = PdfReader(io.BytesIO(pdf)).pages[0]
        positioned_text = []
        page.extract_text(
            visitor_text=lambda text, _cm, tm, _font, _size: positioned_text.append((text, tm[5]))
        )

        def label_y(label):
            return next(y for text, y in positioned_text if label in text)

        def devanagari_y_after(label):
            label_position = next(
                index for index, (text, _y) in enumerate(positioned_text) if label in text
            )
            return next(
                y
                for text, y in positioned_text[label_position + 1 :]
                if any("\u0900" <= character <= "\u097f" for character in text)
            )

        self.assertAlmostEqual(label_y("Hindi:"), devanagari_y_after("Hindi:"), delta=0.5)
        self.assertAlmostEqual(label_y("Marathi:"), devanagari_y_after("Marathi:"), delta=0.5)
        comma_lines = [y for text, y in positioned_text if text.strip() == ","]
        self.assertEqual(len(comma_lines), 2)
        self.assertTrue(all(abs(y - label_y("Hindi:")) < 0.5 for y in comma_lines))

    def test_template_missing_and_unresolved_placeholders_raise_template_error(self):
        template_data = {
            "bank_complaint_letter": {
                "subject": "Complaint Regarding Unauthorized Financial Transaction",
                "template": "To {{bank_name}}\n{{customer_name}} {{masked_account}} {{transaction_date}} {{amount}} {{utr_id}} {{incident_summary}}",
                "placeholders": [
                    "{{customer_name}}", "{{bank_name}}", "{{masked_account}}",
                    "{{transaction_date}}", "{{amount}}", "{{utr_id}}", "{{incident_summary}}",
                ],
            }
        }

        def open_template(_path, mode="r", encoding=None, **_kwargs):
            return io.StringIO(json.dumps(template_data))

        template_data["bank_complaint_letter"]["placeholders"].remove("{{utr_id}}")
        with patch.object(Path, "open", open_template):
            with self.assertRaisesRegex(LetterTemplateError, "required placeholder"):
                generate_complaint_letter(self.details)

        template_data["bank_complaint_letter"]["placeholders"].append("{{utr_id}}")
        template_data["bank_complaint_letter"]["template"] += " {{unexpected}}"
        with patch.object(Path, "open", open_template):
            with self.assertRaisesRegex(LetterTemplateError, "unresolved placeholders"):
                generate_complaint_letter(self.details)

    def test_service_outputs_in_memory_and_exposes_no_file_path(self):
        self.assertNotIn("path", generate_complaint_pdf.__annotations__)
        self.assertEqual(generate_complaint_pdf.__annotations__["return"], "bytes")
        # The PDF renderer's output target is an in-memory buffer, not a path.
        self.assertIn("BytesIO()", __import__("inspect").getsource(generate_pdf_from_text))


if __name__ == "__main__":
    unittest.main()
