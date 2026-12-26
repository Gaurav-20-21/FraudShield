
import ipaddress
import json
import re
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = BASE_DIR / "data" / "fraudshield.db"


def get_connection():
    """Create and return a SQLite database connection."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    return connection


def initialize_database():
    """Create FraudShield database tables if they do not exist."""
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS blocked_domains (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL UNIQUE,
                reason TEXT,
                source TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS blocked_phrases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phrase TEXT NOT NULL UNIQUE,
                category TEXT,
                reason TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.commit()

    finally:
        connection.close()


def normalize_domain(domain):
    """Validate and normalize a hostname for blocklist operations."""
    if not isinstance(domain, str) or not domain.strip():
        raise ValueError("Domain must be a non-empty string.")

    domain = domain.strip().lower().rstrip(".")

    # Accept hostnames only, not complete URLs or host:port values.
    if any(char in domain for char in ("/", "\\", ":", "@", "?", "#")):
        raise ValueError("Enter a hostname, not a URL or address with a port.")

    if any(char.isspace() for char in domain):
        raise ValueError("Domain cannot contain whitespace.")

    try:
        domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        raise ValueError("Invalid domain name.")

    try:
        ipaddress.ip_address(domain)
        raise ValueError("IP addresses are not accepted as domains.")
    except ValueError as error:
        if str(error) == "IP addresses are not accepted as domains.":
            raise

    if len(domain) > 253 or "." not in domain:
        raise ValueError("Enter a valid fully qualified domain name.")

    labels = domain.split(".")

    for label in labels:
        if (
            not label
            or len(label) > 63
            or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
        ):
            raise ValueError("Invalid domain name.")

    return domain


def add_blocked_domain(domain, reason="", source=""):
    """Add a domain to the blocklist."""
    domain = normalize_domain(domain)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            INSERT OR IGNORE INTO blocked_domains
            (domain, reason, source)
            VALUES (?, ?, ?)
        """, (domain, reason, source))

        connection.commit()

        return cursor.rowcount == 1

    finally:
        connection.close()


def add_blocked_phrase(phrase, category="", reason=""):
    """Add a suspicious phrase to the blocklist."""
    if not isinstance(phrase, str) or not phrase.strip():
        raise ValueError("Phrase must be a non-empty string.")

    phrase = phrase.strip().lower()

    if len(phrase) > 200:
        raise ValueError("Phrase cannot exceed 200 characters.")

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            INSERT OR IGNORE INTO blocked_phrases
            (phrase, category, reason)
            VALUES (?, ?, ?)
        """, (phrase, category, reason))

        connection.commit()

        return cursor.rowcount == 1

    finally:
        connection.close()


def find_blocked_domain(domain):
    """Find an exact blocked domain or one of its subdomains efficiently."""
    try:
        domain = normalize_domain(domain)
    except ValueError:
        return None

    connection = get_connection()

    try:
        labels = domain.split(".")

        # Check the full hostname, then each parent domain.
        # UNIQUE(domain) provides an index for exact lookups.
        for index in range(len(labels) - 1):
            candidate = ".".join(labels[index:])

            row = connection.execute(
                """
                SELECT domain, reason, source
                FROM blocked_domains
                WHERE domain = ?
                """,
                (candidate,)
            ).fetchone()

            if row is not None:
                return dict(row)

        return None

    finally:
        connection.close()


def is_domain_blocked(domain):
    """Check whether a domain or its subdomain is blocklisted."""
    return find_blocked_domain(domain) is not None


def find_blocked_phrases(message):
    """Return blocklisted phrases found as separate word sequences."""
    if not isinstance(message, str):
        raise ValueError("Message must be a string.")

    if len(message) > 10000:
        raise ValueError("Message cannot exceed 10000 characters.")

    message = message.lower()

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT phrase, category, reason
            FROM blocked_phrases
        """)

        rows = cursor.fetchall()
        matches = []

        for row in rows:
            phrase = row["phrase"]

            pattern = (
                r"(?<!\w)"
                + re.escape(phrase)
                + r"(?!\w)"
            )

            if re.search(pattern, message, re.IGNORECASE):
                matches.append(dict(row))

        return matches

    finally:
        connection.close()


def seed_blocklists(seed_file=None):
    """Load validated blocklist entries from JSON into SQLite atomically."""

    if seed_file is None:
        seed_file = BASE_DIR / "data" / "blocklist.json"

    seed_file = Path(seed_file)

    if not seed_file.is_file():
        raise FileNotFoundError(
            f"Blocklist seed file not found: {seed_file}"
        )

    with seed_file.open("r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("Blocklist file must contain a JSON object.")

    domains = data.get("domains")
    phrases = data.get("phrases")

    if not isinstance(domains, list) or not isinstance(phrases, list):
        raise ValueError("'domains' and 'phrases' must both be lists.")

    # Validate every entry before opening the transaction.
    for entry in domains:
        if not isinstance(entry, dict):
            raise ValueError("Each domain entry must be an object.")

        normalize_domain(entry.get("domain"))

        if not isinstance(entry.get("reason", ""), str):
            raise ValueError("Domain reason must be a string.")

        if not isinstance(entry.get("source", ""), str):
            raise ValueError("Domain source must be a string.")

    for entry in phrases:
        if not isinstance(entry, dict):
            raise ValueError("Each phrase entry must be an object.")

        phrase = entry.get("phrase")

        if not isinstance(phrase, str) or not phrase.strip():
            raise ValueError("Phrase must be a non-empty string.")

        if len(phrase.strip()) > 200:
            raise ValueError("Phrase cannot exceed 200 characters.")

        if not isinstance(entry.get("category", ""), str):
            raise ValueError("Phrase category must be a string.")

        if not isinstance(entry.get("reason", ""), str):
            raise ValueError("Phrase reason must be a string.")

    added_domains = 0
    added_phrases = 0

    connection = get_connection()

    try:
        connection.execute("BEGIN")

        for entry in domains:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO blocked_domains
                (domain, reason, source)
                VALUES (?, ?, ?)
                """,
                (
                    normalize_domain(entry["domain"]),
                    entry.get("reason", ""),
                    entry.get("source", "")
                )
            )

            added_domains += cursor.rowcount

        for entry in phrases:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO blocked_phrases
                (phrase, category, reason)
                VALUES (?, ?, ?)
                """,
                (
                    entry["phrase"].strip().lower(),
                    entry.get("category", ""),
                    entry.get("reason", "")
                )
            )

            added_phrases += cursor.rowcount

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

    return {
        "domains_added": added_domains,
        "phrases_added": added_phrases
    }
