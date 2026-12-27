
import unittest

from app import app


class TestFlaskAPI(unittest.TestCase):

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_home_page_returns_200(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)

    def test_valid_url_request(self):
        response = self.client.post(
            "/api/check-url",
            json={"url": "https://google.com"}
        )

        self.assertEqual(response.status_code, 200)

        data = response.get_json()

        self.assertEqual(
            set(data.keys()),
            {"score", "level", "reasons", "next_steps"}
        )
        self.assertIsInstance(data["score"], int)
        self.assertIn(data["level"], ["Low", "Medium", "High"])
        self.assertIsInstance(data["reasons"], list)
        self.assertIsInstance(data["next_steps"], list)

    def test_valid_scam_message_request(self):
        response = self.client.post(
            "/api/check-message",
            json={
                "message": (
                    "Your bank account will be blocked. "
                    "Share your OTP immediately."
                )
            }
        )

        self.assertEqual(response.status_code, 200)

        data = response.get_json()

        self.assertEqual(
            set(data.keys()),
            {"score", "level", "reasons", "next_steps"}
        )
        self.assertIsInstance(data["score"], int)
        self.assertEqual(data["level"], "High")
        self.assertIsInstance(data["reasons"], list)
        self.assertIsInstance(data["next_steps"], list)

    def test_missing_url_returns_400(self):
        response = self.client.post(
            "/api/check-url",
            json={}
        )

        self.assertEqual(response.status_code, 400)

    def test_missing_message_returns_400(self):
        response = self.client.post(
            "/api/check-message",
            json={}
        )

        self.assertEqual(response.status_code, 400)

    def test_empty_url_returns_400(self):
        response = self.client.post(
            "/api/check-url",
            json={"url": ""}
        )

        self.assertEqual(response.status_code, 400)

    def test_empty_message_returns_400(self):
        response = self.client.post(
            "/api/check-message",
            json={"message": ""}
        )

        self.assertEqual(response.status_code, 400)

    def test_url_wrong_type_returns_400(self):
        response = self.client.post(
            "/api/check-url",
            json={"url": 12345}
        )

        self.assertEqual(response.status_code, 400)

    def test_message_wrong_type_returns_400(self):
        response = self.client.post(
            "/api/check-message",
            json={"message": ["hello", "world"]}
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_json_returns_400(self):
        response = self.client.post(
            "/api/check-url",
            data="{invalid json",
            content_type="application/json"
        )

        self.assertEqual(response.status_code, 400)

    def test_wrong_content_type_returns_415(self):
        response = self.client.post(
            "/api/check-url",
            data="url=https://google.com",
            content_type="application/x-www-form-urlencoded"
        )

        self.assertEqual(response.status_code, 415)

    def test_oversized_request_returns_413(self):
        response = self.client.post(
            "/api/check-message",
            json={"message": "A" * 70000}
        )

        self.assertEqual(response.status_code, 413)

    def test_security_headers_present_on_homepage(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)

        expected_headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Permissions-Policy": (
                "camera=(), microphone=(), geolocation=()"
            ),
            "Content-Security-Policy": (
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self'; "
                "connect-src 'self'; "
                "img-src 'self'; "
                "font-src 'self'; "
                "object-src 'none'; "
                "base-uri 'self'; "
                "frame-ancestors 'none'; "
                "form-action 'self'"
            ),
        }

        for header, expected_value in expected_headers.items():
            with self.subTest(header=header):
                self.assertEqual(
                    response.headers.get(header),
                    expected_value
                )

    def test_security_headers_present_on_api_and_static_responses(self):
        responses = [
            self.client.get("/static/style.css"),
            self.client.get("/static/script.js"),
            self.client.post(
                "/api/check-url",
                json={"url": "https://google.com"}
            ),
            self.client.post(
                "/api/check-message",
                json={"message": "Hello"}
            ),
        ]

        for response in responses:
            with self.subTest(status=response.status_code):
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.headers.get("X-Content-Type-Options"),
                    "nosniff"
                )
                self.assertEqual(
                    response.headers.get("X-Frame-Options"),
                    "DENY"
                )
                self.assertIsNotNone(
                    response.headers.get("Content-Security-Policy")
                )

                response.close()


if __name__ == "__main__":
    unittest.main()
