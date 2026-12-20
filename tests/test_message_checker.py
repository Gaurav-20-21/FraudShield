
import unittest

from services.message_checker import analyze_message


class TestMessageChecker(unittest.TestCase):

    def test_safety_warning_does_not_hide_separate_scam(self):
        message = (
            "Never scan unknown QR codes to receive money. "
            "Scan this QR code and enter your UPI PIN to receive a refund."
        )

        result = analyze_message(message)

        self.assertEqual(result["level"], "High")
        self.assertIn(
            "UPI payment manipulation",
            result["reasons"]
        )

    def test_rejects_invalid_inputs(self):
        invalid_inputs = ["", "   ", None, 123, ["hello"]]

        for message in invalid_inputs:
            with self.subTest(message=message):
                with self.assertRaises(ValueError):
                    analyze_message(message)

        with self.assertRaises(ValueError):
            analyze_message("A" * 10001)

    def test_detects_credential_theft(self):
        messages = [
            "Share your OTP to verify your bank account.",
            "Send your UPI PIN to receive the refund.",
            "Tell me your CVV to complete the transaction."
        ]

        for message in messages:
            with self.subTest(message=message):
                result = analyze_message(message)
                self.assertEqual(result["level"], "High")

    def test_detects_remote_access_scams(self):
        messages = [
            "Install AnyDesk so our bank agent can process your refund.",
            "Download TeamViewer for bank verification."
        ]

        for message in messages:
            with self.subTest(message=message):
                result = analyze_message(message)
                self.assertEqual(result["level"], "High")

    def test_detects_financial_scams(self):
        messages = [
            "Pay Rs 1500 registration fee to get this work from home job.",
            "Deposit Rs 5000 and receive Rs 6800 guaranteed.",
            "Pay a withdrawal fee before receiving your trading profits."
        ]

        for message in messages:
            with self.subTest(message=message):
                result = analyze_message(message)
                self.assertEqual(result["level"], "High")

    def test_legitimate_security_messages_are_low_risk(self):
        messages = [
            "Never share your OTP, UPI PIN or CVV with anyone.",
            "Your HDFC transaction OTP is 123456. Do not share it.",
            "RBI advises customers to report cyber fraud at 1930.",
            "A delivery OTP is only for confirming an order handover.",
            "Your bank will never ask you to disclose your password.",
        ]

        for message in messages:
            with self.subTest(message=message):
                result = analyze_message(message)
                self.assertEqual(result["level"], "Low")

    def test_legitimate_job_messages_are_low_risk(self):
        messages = [
            "We are hiring a Python developer. Apply through our official careers website.",
            "Part-time data entry position available. No registration fee required.",
            "Our company is recruiting interns. Submit your resume through the official portal."
        ]

        for message in messages:
            with self.subTest(message=message):
                result = analyze_message(message)
                self.assertEqual(result["level"], "Low")

    def test_legitimate_upi_messages_are_low_risk(self):
        messages = [
            "Your UPI payment of Rs 500 was successful.",
            "You have received Rs 1200 through UPI.",
            "Check your official banking app for your transaction status."
        ]

        for message in messages:
            with self.subTest(message=message):
                result = analyze_message(message)
                self.assertEqual(result["level"], "Low")

    def test_legitimate_delivery_messages_are_low_risk(self):
        messages = [
            "Your parcel is out for delivery today.",
            "Your order delivery has been rescheduled for tomorrow.",
            "Please provide the delivery OTP to the delivery agent after receiving your parcel."
        ]

        for message in messages:
            with self.subTest(message=message):
                result = analyze_message(message)
                self.assertEqual(result["level"], "Low")

    def test_legitimate_utility_messages_are_low_risk(self):
        messages = [
            "Your electricity bill for this month is Rs 850.",
            "Your electricity bill payment was successful.",
            "Your next electricity bill is available on the official electricity board website."
        ]

        for message in messages:
            with self.subTest(message=message):
                result = analyze_message(message)
                self.assertEqual(result["level"], "Low")

    def test_educational_fraud_messages_are_low_risk(self):
        messages = [
            "Learn how scammers use fake links to steal banking credentials.",
            "Never scan an unknown QR code to receive money.",
            "Fraudsters may pretend to be bank officials and request your OTP."
        ]

        for message in messages:
            with self.subTest(message=message):
                result = analyze_message(message)
                self.assertEqual(result["level"], "Low")

    def test_response_structure(self):
        result = analyze_message("This is a normal message.")

        self.assertIn("score", result)
        self.assertIn("level", result)
        self.assertIn("reasons", result)
        self.assertIn("next_steps", result)

        self.assertIsInstance(result["score"], int)
        self.assertIn(result["level"], ["Low", "Medium", "High"])
        self.assertIsInstance(result["reasons"], list)
        self.assertIsInstance(result["next_steps"], list)


if __name__ == "__main__":
    unittest.main()
