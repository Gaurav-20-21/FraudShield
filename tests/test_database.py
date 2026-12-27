import json
import tempfile
import unittest
import sqlite3
from pathlib import Path
from unittest.mock import patch

from services import database


class TestDatabase(unittest.TestCase):

    def test_seed_blocklists_rolls_back_on_database_error(self):
        seed_file = Path(self.temp_dir.name) / "blocklist.json"

        seed_file.write_text(
            json.dumps({
                "domains": [
                    {"domain": "fraud-test.example"}
                ],
                "phrases": [
                    {"phrase": "claim free reward"}
                ]
            }),
            encoding="utf-8"
        )

        real_get_connection = database.get_connection

        class FailingConnection:
            def __init__(self, connection):
                self.connection = connection

            def execute(self, sql, parameters=()):
                if "INSERT OR IGNORE INTO blocked_phrases" in sql:
                    raise sqlite3.OperationalError(
                        "Simulated database failure"
                    )
                return self.connection.execute(sql, parameters)

            def __getattr__(self, name):
                return getattr(self.connection, name)

        with patch.object(
            database,
            "get_connection",
            side_effect=lambda: FailingConnection(real_get_connection())
        ):
            with self.assertRaises(sqlite3.OperationalError):
                database.seed_blocklists(seed_file)

        self.assertIsNone(
            database.find_blocked_domain("fraud-test.example")
        )

        self.assertEqual(
            database.find_blocked_phrases("claim free reward"),
            []
        )

    def test_seed_blocklists_adds_valid_entries(self):
        seed_file = Path(self.temp_dir.name) / "blocklist.json"

        seed_data = {
            "domains": [
                {
                    "domain": "fraud-test.example",
                    "reason": "Known phishing domain",
                    "source": "Test source"
                }
            ],
            "phrases": [
                {
                    "phrase": "claim free reward",
                    "category": "Prize scam",
                    "reason": "Test phrase"
                }
            ]
        }

        seed_file.write_text(
            json.dumps(seed_data),
            encoding="utf-8"
        )

        result = database.seed_blocklists(seed_file)

        self.assertEqual(result["domains_added"], 1)
        self.assertEqual(result["phrases_added"], 1)

        self.assertIsNotNone(
            database.find_blocked_domain("fraud-test.example")
        )

        self.assertEqual(
            len(database.find_blocked_phrases("claim free reward")),
            1
        )

    def test_seed_blocklists_is_idempotent(self):
        seed_file = Path(self.temp_dir.name) / "blocklist.json"

        seed_file.write_text(
            json.dumps({
                "domains": [
                    {"domain": "fraud-test.example"}
                ],
                "phrases": [
                    {"phrase": "claim free reward"}
                ]
            }),
            encoding="utf-8"
        )

        first_result = database.seed_blocklists(seed_file)
        second_result = database.seed_blocklists(seed_file)

        self.assertEqual(first_result["domains_added"], 1)
        self.assertEqual(first_result["phrases_added"], 1)
        self.assertEqual(second_result["domains_added"], 0)
        self.assertEqual(second_result["phrases_added"], 0)

    def test_seed_blocklists_rejects_invalid_entry_without_partial_insert(self):
        seed_file = Path(self.temp_dir.name) / "blocklist.json"

        seed_file.write_text(
            json.dumps({
                "domains": [
                    {"domain": "fraud-test.example"},
                    {"domain": "invalid domain"}
                ],
                "phrases": []
            }),
            encoding="utf-8"
        )

        with self.assertRaises(ValueError):
            database.seed_blocklists(seed_file)

        self.assertIsNone(
            database.find_blocked_domain("fraud-test.example")
        )

    def test_seed_blocklists_rejects_invalid_structure(self):
        seed_file = Path(self.temp_dir.name) / "blocklist.json"

        seed_file.write_text(
            json.dumps({"domains": "not-a-list", "phrases": []}),
            encoding="utf-8"
        )

        with self.assertRaises(ValueError):
            database.seed_blocklists(seed_file)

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

    def test_find_deeply_nested_blocked_subdomain(self):
        database.add_blocked_domain("fraud-test.example")

        result = database.find_blocked_domain(
            "login.account.secure.fraud-test.example"
        )

        self.assertIsNotNone(result)
        self.assertEqual(result["domain"], "fraud-test.example")

    def test_deceptive_domain_suffix_not_blocked(self):
        database.add_blocked_domain("fraud-test.example")

        result = database.find_blocked_domain(
            "fraud-test.example.evil.com"
        )

        self.assertIsNone(result)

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
