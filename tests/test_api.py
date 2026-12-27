"""Flask integration tests for the Golden Hour JSON and PDF APIs."""

import io
import logging
import unittest
from unittest.mock import patch

from pypdf import PdfReader

import app as flask_app


class GoldenHourApiTests(unittest.TestCase):
    def setUp(self):
        flask_app.app.config.update(TESTING=True)
        self.client = flask_app.app.test_client()
        self.emergency_payload = {
            "fraud_type": "upi_fraud",
            "payment_mode": "UPI",
            "transaction_date": "2026-12-26",
            "transaction_time": "14:30",
        }
        self.details = {
            "customer_name": "Example Customer",
            "bank_name": "Example Bank",
            "masked_account": "XXXX1234",
            "transaction_date": "2026-12-26",
            "amount": "10000",
            "utr_id": "123456789012",
            "incident_summary": "Unauthorized transaction.",
        }

    def post_json(self, path, payload):
        return self.client.post(path, json=payload)

    def test_emergency_response_returns_structured_guidance(self):
        response = self.post_json("/api/emergency-response", self.emergency_payload)
        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(body), {"success", "data"})
        self.assertTrue(body["success"])
        self.assertTrue(body["data"]["actions"])
        guidance = body["data"]["reporting_guidance"]
        self.assertEqual(guidance["helpline"], "1930")
        self.assertEqual(guidance["portal"], "https://cybercrime.gov.in/")
        self.assertIn("rbi_guidance", guidance)
        self.assertIn("applicable_conditions", body["data"]["reporting_deadlines"])
        self.assertIn("items", body["data"]["evidence_checklist"])

    def test_emergency_response_accepts_optional_bank_category(self):
        payload = dict(self.emergency_payload, bank_category="commercial_bank")
        response = self.post_json("/api/emergency-response", payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"]["reporting_guidance"]["rbi_guidance"]["regime"], "before_2027")

    def test_emergency_response_rejects_missing_fields_and_invalid_datetime(self):
        for payload in (
            {"fraud_type": "upi_fraud"},
            dict(self.emergency_payload, transaction_date="2026-02-30"),
            dict(self.emergency_payload, transaction_time="25:70"),
        ):
            with self.subTest(payload=payload):
                response = self.post_json("/api/emergency-response", payload)
                self.assertEqual(response.status_code, 400)
                self.assert_api_error(response)

    def test_emergency_response_rejects_unknown_fraud_and_payment_modes(self):
        for override in ({"fraud_type": "invented fraud"}, {"payment_mode": "invented mode"}):
            response = self.post_json("/api/emergency-response", dict(self.emergency_payload, **override))
            self.assertEqual(response.status_code, 400)
            self.assert_api_error(response)

    def test_emergency_response_service_failure_is_generic(self):
        private_text = "OTP=938201"
        log_output = io.StringIO()
        handler = logging.StreamHandler(log_output)
        flask_app.app.logger.addHandler(handler)
        try:
            with patch.object(flask_app, "generate_emergency_response", side_effect=RuntimeError(private_text)):
                response = self.post_json("/api/emergency-response", self.emergency_payload)
        finally:
            flask_app.app.logger.removeHandler(handler)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn(private_text, response.get_data(as_text=True))
        self.assertNotIn(private_text, log_output.getvalue())
        self.assert_api_error(response)

    def test_letter_preview_and_service_masking(self):
        response = self.post_json("/api/generate-letter", {"details": self.details})
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(set(body), {"success", "data"})
        letter = body["data"]["letter_text"]
        self.assertTrue(letter)
        self.assertIn("****1234", letter)
        self.assertNotIn("XXXX1234", letter)

    def test_letter_preview_rejects_missing_invalid_and_credentials(self):
        cases = (
            {},
            {"details": {}},
            {"details": dict(self.details, transaction_date="not a date")},
            {"details": dict(self.details, incident_summary="OTP: 123456")},
            {"details": dict(self.details, password="secret")},
        )
        for payload in cases:
            with self.subTest(payload=payload):
                response = self.post_json("/api/generate-letter", payload)
                self.assertEqual(response.status_code, 400)
                self.assert_api_error(response)

    def test_pdf_download_headers_signature_and_no_disk_persistence(self):
        with patch.object(flask_app, "generate_pdf_from_text", wraps=flask_app.generate_pdf_from_text) as generate:
            response = self.post_json("/api/download-letter", {"letter_text": "Complaint letter."})
            generate.assert_called_once_with("Complaint letter.")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "application/pdf")
            self.assertIn('attachment; filename=fraud-complaint-letter.pdf', response.headers["Content-Disposition"])
            self.assertTrue(response.data.startswith(b"%PDF"))
            self.assertTrue(PdfReader(io.BytesIO(response.data)).pages)

    def test_pdf_download_rejects_empty_missing_and_credential_content(self):
        for payload in ({}, {"letter_text": " "}, {"letter_text": "PIN: 1234"}):
            with self.subTest(payload=payload):
                response = self.post_json("/api/download-letter", payload)
                self.assertEqual(response.status_code, 400)
                self.assert_api_error(response)

    def test_pdf_service_failure_is_json(self):
        private_text = "OTP=938201"
        log_output = io.StringIO()
        handler = logging.StreamHandler(log_output)
        flask_app.app.logger.addHandler(handler)
        try:
            with patch.object(flask_app, "generate_pdf_from_text", side_effect=RuntimeError(private_text)):
                response = self.post_json("/api/download-letter", {"letter_text": "Complaint letter."})
        finally:
            flask_app.app.logger.removeHandler(handler)
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.mimetype, "application/json")
        self.assertNotIn(private_text, response.get_data(as_text=True))
        self.assertNotIn(private_text, log_output.getvalue())

    def test_existing_url_and_message_apis_still_work(self):
        self.assertEqual(self.post_json("/api/check-url", {"url": "https://example.com"}).status_code, 200)
        self.assertEqual(self.post_json("/api/check-message", {"message": "hello"}).status_code, 200)

    def assert_api_error(self, response):
        body = response.get_json()
        self.assertEqual(body.get("success"), False)
        self.assertIsInstance(body.get("error"), str)
        self.assertTrue(body["error"])


if __name__ == "__main__":
    unittest.main()
