
import unittest

from services.url_checker import analyze_url, normalize_browser_ipv4


class TestBrowserIPv4Normalization(unittest.TestCase):

    def test_loopback_aliases_normalize_to_localhost(self):
        aliases = [
            "127.1",
            "2130706433",
            "0x7f000001",
            "0177.0.0.1",
        ]

        for hostname in aliases:
            with self.subTest(hostname=hostname):
                self.assertEqual(
                    normalize_browser_ipv4(hostname),
                    "127.0.0.1",
                )

    def test_abbreviated_private_address(self):
        self.assertEqual(
            normalize_browser_ipv4("192.168.1"),
            "192.168.0.1",
        )

    def test_hexadecimal_private_address(self):
        self.assertEqual(
            normalize_browser_ipv4("0xc0a80101"),
            "192.168.1.1",
        )

    def test_empty_hexadecimal_digits_represent_zero(self):
        self.assertEqual(
            normalize_browser_ipv4("0x"),
            "0.0.0.0",
        )

    def test_invalid_hexadecimal_suffix_is_ordinary_domain(self):
        self.assertIsNone(normalize_browser_ipv4("0xg"))

    def test_ordinary_domain_is_not_normalized(self):
        self.assertIsNone(normalize_browser_ipv4("google.com"))

    def test_invalid_octal_address_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize_browser_ipv4("08")

    def test_out_of_range_address_is_rejected(self):
        invalid_hosts = [
            "999.999.999.999",
            "127.0.0.256",
            "0x100000000",
            "127.0.0.1.2.3",
        ]

        for hostname in invalid_hosts:
            with self.subTest(hostname=hostname):
                with self.assertRaises(ValueError):
                    normalize_browser_ipv4(hostname)


class TestBrowserIPv4URLAnalysis(unittest.TestCase):

    def test_loopback_aliases_are_detected_as_local_ips(self):
        aliases = [
            "127.1",
            "2130706433",
            "0x7f000001",
            "0177.0.0.1",
        ]

        for hostname in aliases:
            with self.subTest(hostname=hostname):
                result = analyze_url(f"https://{hostname}")

                self.assertIn(
                    "Website uses an IP address instead of a domain name.",
                    result["reasons"],
                )
                self.assertIn(
                    "URL points to a local or private network address.",
                    result["reasons"],
                )
                self.assertEqual(result["level"], "Medium")

    def test_http_loopback_alias_has_http_warning(self):
        result = analyze_url("http://127.1")

        self.assertIn(
            "Website does not use HTTPS encryption.",
            result["reasons"],
        )
        self.assertIn(
            "URL points to a local or private network address.",
            result["reasons"],
        )

    def test_incomplete_urls_are_rejected(self):
        invalid_urls = [
            "http",
            "https",
            "http:",
            "https:",
            "http://",
            "https://",
        ]

        for url in invalid_urls:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    analyze_url(url)

    def test_genuine_domain_is_not_misclassified(self):
        result = analyze_url("https://google.com")

        self.assertEqual(result["score"], 0)
        self.assertEqual(result["level"], "Low")
        self.assertEqual(
            result["reasons"],
            ["No common suspicious URL patterns were detected."],
        )


    def test_abbreviated_private_ip_is_detected(self):
        result = analyze_url("https://192.168.1")

        self.assertIn(
            "URL points to a local or private network address.",
            result["reasons"],
        )

    def test_public_ip_is_not_classified_as_private(self):
        result = analyze_url("https://8.8.8.8")

        self.assertIn(
            "Website uses an IP address instead of a domain name.",
            result["reasons"],
        )
        self.assertNotIn(
            "URL points to a local or private network address.",
            result["reasons"],
        )


if __name__ == "__main__":
    unittest.main()
