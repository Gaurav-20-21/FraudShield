
from services.url_checker import analyze_url


# URLs expected to have no common suspicious indicators.
safe_test_urls = [
    "https://gemini.google.com",
    "https://ai.google.dev",
    "https://google.com",
    "https://www.amazon.in",
    "https://www.sbi.co.in",
    "https://www.microsoft.com",
    "https://example.com",
    "example.com:8080",
    "https://modern.com",
    "https://minimum.com",
    "https://origin.com",
    "https://login.microsoft.com",
    "https://login.paypal.com",
    "https://microsoft.com",
    "https://paypal.com",
    "https://amazon.com",
    "https://google.com",
]


# URLs expected to trigger brand impersonation detection.
brand_test_urls = [
    "https://geminiai.1234.in",
    "https://gemini-login.fake-site.com",
    "https://secure-login-paypal.example.com",
    "https://amazon-account-verify.xyz",
    "https://sbi-update-login.top",
    "https://paypal.com.fake-site.xyz",
    "https://sbi.co.in.fake-site.xyz",
    "https://paypa1-login.example.com",
    "https://paypa1.com",
    "https://arnazon-login.xyz",
    "https://g00gle-security.top",
    "https://paypaI-login.example.com",
]


# Other suspicious URL patterns.
risk_test_urls = [
    "http://example.com",
    "http://google.com",
    "http://192.168.1.1/login",
    "https://192.168.1.1",
    "https://bit.ly/abc123",
    "https://tinyurl.com/test",
    "http://example.xyz",
    "https://login-example.top",
    "https://account-check.click",
    "https://example.com/" + "a" * 120,
    "https://login.example.com.account.verify.example.com",
    "https://admin:password@example.com",
]


# Malformed URLs expected to be rejected.
invalid_test_urls = [
    "",
    "   ",
    "ftp://example.com",
    "https://",
    "https://example.com:99999",
    "https://example.com:abc",
    "https://exa mple.com",
    "https://-invalid.com",
    "https://example..com",
    "https://example.com\\@evil.com",
]

# Localhost and private network address tests.
local_network_test_urls = [
    "http://localhost",
    "https://localhost",
    "http://127.0.0.1",
    "https://127.0.0.1",
    "https://[::1]",
    "https://192.168.1.1",
    "https://10.0.0.1",
]

passed = 0
failed = 0


def check(condition, description):
    global passed, failed

    if condition:
        print("[PASS]", description)
        passed += 1
    else:
        print("[FAIL]", description)
        failed += 1


print("\n========== GENUINE DOMAIN TESTS ==========")

for url in safe_test_urls:
    result = analyze_url(url)

    print("\nURL:", url)
    print("Score:", result["score"])
    print("Level:", result["level"])

    check(
        result["score"] == 0,
        f"Genuine domain has zero score: {url}"
    )


print("\n========== BRAND IMPERSONATION TESTS ==========")

for url in brand_test_urls:
    result = analyze_url(url)

    print("\nURL:", url)
    print("Score:", result["score"])
    print("Level:", result["level"])
    print("Reasons:", result["reasons"])

    check(
        any("impersonating" in reason for reason in result["reasons"]),
        f"Brand impersonation detected: {url}"
    )


print("\n========== OTHER RISK TESTS ==========")

for url in risk_test_urls:
    result = analyze_url(url)

    print("\nURL:", url)
    print("Score:", result["score"])
    print("Level:", result["level"])
    print("Reasons:", result["reasons"])

    check(
        result["score"] > 0,
        f"Risk indicator detected: {url}"
    )


print("\n========== INVALID URL TESTS ==========")

for url in invalid_test_urls:

    try:
        analyze_url(url)
        check(False, f"Invalid URL rejected: {url}")

    except ValueError:
        check(True, f"Invalid URL rejected: {url}")

print("\n========== LOCAL NETWORK TESTS ==========")

for url in local_network_test_urls:
    result = analyze_url(url)

    print("\nURL:", url)
    print("Score:", result["score"])
    print("Level:", result["level"])
    print("Reasons:", result["reasons"])

    check(
        any(
            "local" in reason.lower()
            or "private network" in reason.lower()
            for reason in result["reasons"]
        ),
        f"Local/private address identified: {url}"
    )
print("\n========== FINAL SUMMARY ==========")
print("Passed:", passed)
print("Failed:", failed)
print("Total:", passed + failed)

if failed:
    print("\nSome tests failed. Review the results above.")
else:
    print("\nAll tests passed!")
