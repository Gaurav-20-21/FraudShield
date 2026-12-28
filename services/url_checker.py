import re
import ipaddress
from urllib.parse import urlsplit
from services.database import find_blocked_domain


SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co",
    "is.gd", "cutt.ly", "rb.gy",
    "shorturl.at", "ow.ly"
}

SUSPICIOUS_TLDS = {
    "xyz", "top", "click", "work",
    "support", "zip", "mov", "gq"
}

OFFICIAL_BRAND_DOMAINS = {
    "gemini": ("google.com",),
    "google": ("google.com", "google.dev"),
    "amazon": ("amazon.com", "amazon.in"),
    "paypal": ("paypal.com",),
    "microsoft": ("microsoft.com",),
    "apple": ("apple.com",),
    "paytm": ("paytm.com",),
    "phonepe": ("phonepe.com",),
    "sbi": ("sbi.co.in",),
}


def normalize_browser_ipv4(hostname):
    """
    Normalize browser-compatible IPv4 representations.

    Supports decimal, hexadecimal, octal, and abbreviated forms.
    Returns canonical IPv4 text, or None for ordinary domain names.
    Raises ValueError for invalid numeric IPv4 representations.
    """
    parts = hostname.lower().split(".")

    if parts[-1] == "":
        parts.pop()

    if not parts:
        return None

    def parse_number(part):
        if not part:
            raise ValueError("Invalid IPv4 address.")

        if part.startswith("0x"):
            digits = part[2:]
            base = 16
        elif len(part) >= 2 and part.startswith("0"):
            digits = part[1:]
            base = 8
        else:
            digits = part
            base = 10

        if not digits:
            return 0

        valid_digits = {
            8: r"[0-7]+",
            10: r"[0-9]+",
            16: r"[0-9a-f]+",
        }

        if not re.fullmatch(valid_digits[base], digits):
            raise ValueError("Invalid IPv4 address.")

        return int(digits, base)

    # A hostname ending in a non-numeric label is an ordinary domain.
    # Browser IPv4 parsing only applies when the final label is numeric.
    last = parts[-1]

    try:
        parse_number(last)
        ends_in_number = True
    except ValueError:
        ends_in_number = bool(re.fullmatch(r"[0-9]+", last))

    if not ends_in_number:
        return None

    if len(parts) > 4:
        raise ValueError("Invalid IPv4 address.")

    numbers = [parse_number(part) for part in parts]

    if any(number > 255 for number in numbers[:-1]):
        raise ValueError("Invalid IPv4 address.")

    if numbers[-1] >= 256 ** (5 - len(numbers)):
        raise ValueError("Invalid IPv4 address.")

    address = numbers[-1]

    for index, number in enumerate(numbers[:-1]):
        address += number * (256 ** (3 - index))

    return str(ipaddress.IPv4Address(address))


def normalize_brand_lookalike(label):
    """
    Normalize a few common character substitutions
    used in brand-impersonation domains.
    """
    label = label.lower()

    replacements = {
        "rn": "m",
        "0": "o",
        "1": "l",
        "i": "l"
    }

    for old, new in replacements.items():
        label = label.replace(old, new)

    return label


def contains_brand(label, brand):
    label = label.lower()

    # Check the original label first.
    # This is important for short brands like SBI.
    if len(brand) <= 3:
        if brand in label.split("-"):
            return True

        normalized = normalize_brand_lookalike(label)

        return brand in normalized.split("-")

    normalized = normalize_brand_lookalike(label)

    return brand in label or brand in normalized


def is_official_domain(hostname, official_domains):
    """
    Accept an official domain and its genuine subdomains.

    Example:
        login.paypal.com -> official
        paypal.com.fake-site.xyz -> not official
    """
    return any(
        hostname == domain or hostname.endswith("." + domain)
        for domain in official_domains
    )


def analyze_url(url):

    if not isinstance(url, str):
        raise ValueError("URL must be text.")

    url = url.strip()

    if not url:
        raise ValueError("Please enter a URL.")

    if len(url) > 2048:
        raise ValueError("URL is too long.")

    if re.search(r"[\s\\\x00-\x1f\x7f]", url):
        raise ValueError("URL contains invalid whitespace or characters.")

    # Reject scheme-only input instead of treating it as a domain.
    if url.lower() in ("http", "https"):
        raise ValueError("Please enter a complete HTTP or HTTPS URL.")

    # Reject malformed or unsupported explicit schemes.
    if (
        re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url)
        and "://" not in url
        and not re.match(r"^[^/:]+:\d+(?:/|$)", url)
    ):
        raise ValueError("Please enter a valid HTTP or HTTPS URL.")

    # Add HTTPS when the user enters a domain without a scheme.
    if "://" not in url:
        url = "https://" + url

    try:
        parsed = urlsplit(url)

        if parsed.scheme.lower() not in ("http", "https"):
            raise ValueError("Only HTTP and HTTPS URLs are supported.")

        hostname = parsed.hostname

        if not hostname:
            raise ValueError("Invalid URL or missing domain.")

        # Validate the port if one was provided.
        # Accessing parsed.port also catches invalid port values.
        port = parsed.port

        if port is not None and not (1 <= port <= 65535):
            raise ValueError("Invalid port number.")

        original_hostname = hostname.rstrip(".").lower()

        # Convert international domain names to ASCII.
        hostname = (
            original_hostname
            .encode("idna")
            .decode("ascii")
            .lower()
        )

        if not hostname or len(hostname) > 253:
            raise ValueError("Invalid domain name.")

        # Normalize browser-compatible IPv4 representations.
        browser_ipv4 = normalize_browser_ipv4(hostname)

        if browser_ipv4 is not None:
            hostname = browser_ipv4

        # Check whether the hostname is an IP address.
        try:
            ipaddress.ip_address(hostname)
            is_ip_address = True
        except ValueError:
            is_ip_address = False

        # Validate ordinary domain labels.
        if not is_ip_address:
            labels = hostname.split(".")

            if any(
                not label
                or len(label) > 63
                or not re.fullmatch(r"[a-z0-9-]+", label)
                or label.startswith("-")
                or label.endswith("-")
                for label in labels
            ):
                raise ValueError("Invalid domain name.")

    except (ValueError, UnicodeError):
        raise ValueError("Please enter a valid HTTP or HTTPS URL.")

    score = 0
    reasons = []

    def add_risk(points, reason):
        nonlocal score

        if reason not in reasons:
            score += points
            reasons.append(reason)

    # Rule 1: IP address instead of a domain name.
    if is_ip_address:
        add_risk(
            25,
            "Website uses an IP address instead of a domain name."
        )

        ip_address = ipaddress.ip_address(hostname)

        if (
            ip_address.is_loopback
            or ip_address.is_private
            or ip_address.is_link_local
            or ip_address.is_unspecified
        ):
            add_risk(
                10,
                "URL points to a local or private network address."
            )

    # Rule 2: Localhost hostname.
    if hostname == "localhost" or hostname.endswith(".localhost"):
        add_risk(
            10,
            "URL uses a localhost address instead of a public website."
        )

    # Rule 3: HTTP instead of HTTPS.
    if parsed.scheme.lower() == "http":
        add_risk(
            10,
            "Website does not use HTTPS encryption."
        )

    # Rule 4: Known URL shorteners.
    if any(
        hostname == domain or hostname.endswith("." + domain)
        for domain in SHORTENERS
    ):
        add_risk(
            20,
            "URL uses a known link-shortening service."
        )

    # Rule 5: Suspicious top-level domain.
    if not is_ip_address:
        tld = hostname.rsplit(".", 1)[-1]

        if tld in SUSPICIOUS_TLDS:
            add_risk(
                10,
                f"Website uses a less common domain extension: .{tld}"
            )

    # Rule 6: Excessive subdomains.
    if not is_ip_address:
        labels = hostname.split(".")

        if len(labels) > 4:
            add_risk(
                10,
                "Website contains an unusually large number of subdomains."
            )

    # Rule 7: Unusually long URL.
    if len(url) > 100:
        add_risk(
            10,
            "URL is unusually long."
        )

    # Rule 8: Internationalized or Punycode domain.
    if (
        not original_hostname.isascii()
        or any(label.startswith("xn--") for label in hostname.split("."))
    ):
        add_risk(
            20,
            "Website uses an internationalized domain that needs extra verification."
        )

    # Rule 9: Possible brand impersonation.
    if not is_ip_address:
        for brand, official_domains in OFFICIAL_BRAND_DOMAINS.items():

            brand_found = any(
                contains_brand(label, brand)
                for label in labels
            )

            if not brand_found:
                continue

            if not is_official_domain(hostname, official_domains):
                add_risk(
                    30,
                    f"Domain may be impersonating the brand '{brand}'."
                )
                break

    # Rule 10: Username or password embedded in URL.
    if parsed.username is not None or parsed.password is not None:
        add_risk(
            25,
            "URL contains embedded login credentials."
        )

    # Rule 11: Known malicious domain blocklist.
    if not is_ip_address:
        blocked_domain = find_blocked_domain(hostname)

        if blocked_domain:
            add_risk(
                60,
                "Domain or subdomain appears on FraudShield's known malicious domain blocklist."
            )

    # Limit score to 100.
    score = min(score, 100)

    # Classify risk.
    if score >= 60:
        level = "High"
    elif score >= 30:
        level = "Medium"
    else:
        level = "Low"

    # User guidance.
    if reasons:
        next_steps = [
            "Avoid opening the website until it is verified.",
            "Never enter OTP, PIN, CVV or passwords.",
            "Verify the domain using the organisation's official website."
        ]
    else:
        reasons = [
            "No common suspicious URL patterns were detected."
        ]

        next_steps = [
            "No common URL warning was detected, but this does not guarantee safety.",
            "Verify the website before entering personal information.",
            "Never share OTP, PIN, CVV or passwords."
        ]

    return {
        "score": score,
        "level": level,
        "reasons": reasons,
        "next_steps": next_steps
    }
