
import ipaddress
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
    """Find an exact blocked domain or one of its subdomains."""
    try:
        domain = normalize_domain(domain)
    except ValueError:
        return None

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT domain, reason, source
            FROM blocked_domains
        """)

        for row in cursor.fetchall():
            blocked_domain = row["domain"]

            if (
                domain == blocked_domain
                or domain.endswith("." + blocked_domain)
            ):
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
