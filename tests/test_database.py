import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import database


class TestDatabase(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.temp_dir.name) / "test_fraudshield.db"

        self.db_patcher = patch.object(
            database,
            "DATABASE_PATH",
            self.test_db
        )
        self.db_patcher.start()

        database.initialize_database()

    def tearDown(self):
        self.db_patcher.stop()
        self.temp_dir.cleanup()

    def test_database_tables_created(self):
        connection = database.get_connection()

        cursor = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )

        tables = {row["name"] for row in cursor.fetchall()}
        connection.close()

        self.assertIn("blocked_domains", tables)
        self.assertIn("blocked_phrases", tables)

    def test_add_domain(self):
        self.assertTrue(
            database.add_blocked_domain("fraud-test.example")
        )

    def test_duplicate_domain_rejected(self):
        database.add_blocked_domain("fraud-test.example")

        self.assertFalse(
            database.add_blocked_domain("FRAUD-TEST.EXAMPLE")
        )

    def test_find_exact_blocked_domain(self):
        database.add_blocked_domain("fraud-test.example")

        result = database.find_blocked_domain(
            "fraud-test.example"
        )

        self.assertIsNotNone(result)

    def test_find_blocked_subdomain(self):
        database.add_blocked_domain("fraud-test.example")

        result = database.find_blocked_domain(
            "login.fraud-test.example"
        )

        self.assertIsNotNone(result)

    def test_unrelated_domain_not_blocked(self):
        database.add_blocked_domain("fraud-test.example")

        result = database.find_blocked_domain(
            "notfraud-test.example"
        )

        self.assertIsNone(result)

    def test_add_phrase(self):
        self.assertTrue(
            database.add_blocked_phrase("claim free reward")
        )

    def test_duplicate_phrase_rejected(self):
        database.add_blocked_phrase("claim free reward")

        self.assertFalse(
            database.add_blocked_phrase("CLAIM FREE REWARD")
        )

    def test_phrase_matching_is_case_insensitive(self):
        database.add_blocked_phrase("claim free reward")

        result = database.find_blocked_phrases(
            "Please CLAIM FREE REWARD now"
        )

        self.assertEqual(len(result), 1)

    def test_phrase_requires_word_boundaries(self):
        database.add_blocked_phrase("free reward")

        result = database.find_blocked_phrases(
            "This is a free rewards programme"
        )

        self.assertEqual(result, [])

    def test_invalid_domains_rejected(self):
        invalid_domains = [
            "",
            "example.com/path",
            "example.com:443",
            "192.168.1.1",
            "invalid domain.com",
            "-invalid.com",
            "example..com"
        ]

        for domain in invalid_domains:
            with self.subTest(domain=domain):
                with self.assertRaises(ValueError):
                    database.add_blocked_domain(domain)

    def test_invalid_phrases_rejected(self):
        invalid_phrases = [
            "",
            "   ",
            None,
            "x" * 201
        ]

        for phrase in invalid_phrases:
            with self.subTest(phrase=phrase):
                with self.assertRaises(ValueError):
                    database.add_blocked_phrase(phrase)


if __name__ == "__main__":
    unittest.main()
