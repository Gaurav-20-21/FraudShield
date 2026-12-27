"""Flask integration tests for the Golden Hour JSON and PDF APIs."""

import io
import logging
import os
import tempfile
import unittest
from pathlib import Path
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

    def test_emergency_response_rejects_unsupported_bank_category(self):
        payload = dict(self.emergency_payload, bank_category="unsupported institution")
        response = self.post_json("/api/emergency-response", payload)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["success"], False)
        self.assertIn("bank_category is not one of the supported", response.get_json()["error"])

    def test_emergency_response_uses_the_documented_date_boundary(self):
        cases = (
            ("2026-12-31", "23:59", "before_2027", "RBI/2017-18/15"),
            ("2027-01-01", "00:00", "from_2027", "RBI/2026-27/167"),
            ("2027-01-02", "00:00", "from_2027", "RBI/2026-27/167"),
        )
        for transaction_date, transaction_time, regime, direction_number in cases:
            with self.subTest(transaction_date=transaction_date):
                payload = dict(
                    self.emergency_payload,
                    transaction_date=transaction_date,
                    transaction_time=transaction_time,
                    bank_category="commercial_bank",
                )
                response = self.post_json("/api/emergency-response", payload)
                self.assertEqual(response.status_code, 200)
                body = response.get_json()
                guidance = body["data"]["reporting_guidance"]["rbi_guidance"]
                self.assertEqual(guidance["regime"], regime)
                self.assertIn(direction_number, guidance["applicable_direction"]["number"])
                warning = body["data"]["reporting_guidance"]["warning"]
                self.assertIn("No recovery, refund, or zero-liability outcome is guaranteed", warning)
                self.assertIn("depend on the facts", warning)
                if regime == "from_2027":
                    self.assertTrue(guidance["compensation"]["conditional"])
                    self.assertIn("not guaranteed", guidance["compensation"]["summary"])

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

    def test_letter_generation_unexpected_exception_does_not_leak_to_response_or_logs(self):
        marker = "SENSITIVE_EXCEPTION_MARKER_12345"
        log_output = io.StringIO()
        handler = logging.StreamHandler(log_output)
        flask_app.app.logger.addHandler(handler)
        try:
            with patch.object(
                flask_app,
                "generate_complaint_letter",
                side_effect=RuntimeError(marker),
            ):
                response = self.post_json("/api/generate-letter", {"details": self.details})
        finally:
            flask_app.app.logger.removeHandler(handler)

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.get_json(),
            {
                "success": False,
                "error": "Complaint letter generation is temporarily unavailable.",
            },
        )
        self.assertNotIn(marker, response.get_data(as_text=True))
        self.assertNotIn(marker, log_output.getvalue())
        self.assertNotIn("Traceback", log_output.getvalue())

    def test_pdf_download_headers_signature_and_no_disk_persistence(self):
        with patch.object(flask_app, "generate_pdf_from_text", wraps=flask_app.generate_pdf_from_text) as generate:
            response = self.post_json("/api/download-letter", {"letter_text": "Complaint letter."})
            generate.assert_called_once_with("Complaint letter.")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "application/pdf")
            self.assertIn('attachment; filename=fraud-complaint-letter.pdf', response.headers["Content-Disposition"])
            self.assertTrue(response.data.startswith(b"%PDF"))
            self.assertTrue(PdfReader(io.BytesIO(response.data)).pages)

    def test_pdf_download_does_not_create_a_pdf_file(self):
        with tempfile.TemporaryDirectory(prefix="fraudshield-api-pdf-") as isolated_directory:
            isolated_path = Path(isolated_directory)
            previous_directory = Path.cwd()
            try:
                os.chdir(isolated_path)
                pdf_files_before = sorted(
                    path.relative_to(isolated_path).as_posix()
                    for path in isolated_path.rglob("*")
                    if path.is_file() and path.suffix.lower() == ".pdf"
                )
                response = self.post_json(
                    "/api/download-letter",
                    {"letter_text": "A valid complaint letter for PDF download."},
                )
                pdf_files_after = sorted(
                    path.relative_to(isolated_path).as_posix()
                    for path in isolated_path.rglob("*")
                    if path.is_file() and path.suffix.lower() == ".pdf"
                )
            finally:
                os.chdir(previous_directory)

        self.assertEqual(pdf_files_after, pdf_files_before)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertIn(
            "attachment; filename=fraud-complaint-letter.pdf",
            response.headers["Content-Disposition"],
        )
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

    def test_new_endpoints_reject_unsupported_content_types_with_415_json(self):
        cases = (
            ("/api/emergency-response", {"fraud_type": "x"}),
            ("/api/generate-letter", {"details": {}}),
            ("/api/download-letter", {"letter_text": "text"}),
        )
        for path, payload in cases:
            with self.subTest(path=path):
                response = self.client.post(
                    path,
                    data="x=y",
                    content_type="application/x-www-form-urlencoded",
                )
                self.assertEqual(response.status_code, 415)
                self.assert_api_error(response)

    def test_new_endpoints_reject_malformed_and_non_object_json_with_400(self):
        paths = (
            "/api/emergency-response",
            "/api/generate-letter",
            "/api/download-letter",
        )
        for path in paths:
            malformed = self.client.post(path, data="{bad", content_type="application/json")
            self.assertEqual(malformed.status_code, 400, path)
            self.assert_api_error(malformed)
            for payload in ([], "not an object", 12):
                with self.subTest(path=path, payload=payload):
                    response = self.client.post(path, json=payload)
                    self.assertEqual(response.status_code, 400)
                    self.assert_api_error(response)
            null_response = self.client.post(path, data="null", content_type="application/json")
            self.assertEqual(null_response.status_code, 400, path)
            self.assert_api_error(null_response)

    def test_new_endpoints_reject_missing_required_fields_with_400(self):
        for path in (
            "/api/emergency-response",
            "/api/generate-letter",
            "/api/download-letter",
        ):
            with self.subTest(path=path):
                response = self.post_json(path, {})
                self.assertEqual(response.status_code, 400)
                self.assert_api_error(response)

    def test_new_endpoints_keep_the_golden_hour_413_error_contract(self):
        for path in (
            "/api/emergency-response",
            "/api/generate-letter",
            "/api/download-letter",
        ):
            with self.subTest(path=path):
                response = self.post_json(path, {"oversized": "x" * 70000})
                self.assertEqual(response.status_code, 413)
                self.assert_api_error(response)

    def test_existing_endpoints_keep_their_success_response_contracts(self):
        url_response = self.post_json("/api/check-url", {"url": "https://example.com"})
        message_response = self.post_json("/api/check-message", {"message": "hello"})
        self.assertEqual(url_response.status_code, 200)
        self.assertEqual(message_response.status_code, 200)
        self.assertEqual(set(url_response.get_json()), {"score", "level", "reasons", "next_steps"})
        self.assertEqual(set(message_response.get_json()), {"score", "level", "reasons", "next_steps"})

    def test_existing_endpoints_keep_the_exact_413_error_contract(self):
        expected = {"error": "Request body is too large. Maximum size is 64 KB."}
        for path, payload in (
            ("/api/check-url", {"url": "x" * 70000}),
            ("/api/check-message", {"message": "x" * 70000}),
        ):
            with self.subTest(path=path):
                response = self.post_json(path, payload)
                self.assertEqual(response.status_code, 413)
                self.assertEqual(response.get_json(), expected)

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
