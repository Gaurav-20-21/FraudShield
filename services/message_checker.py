
import re
from services.url_checker import analyze_url


RISK_PATTERNS = {
    "Account verification with link": [
        r"(account|bank|kyc).{0,50}(verify|verification|restricted|suspended|blocked)",
        r"(verify|verification).{0,50}(identity|kyc)"
    ],

    "OTP/PIN request": [
        r"\botp\b",
        r"\bpin\b",
        r"\bcvv\b",
        r"share.{0,20}(otp|pin|cvv)",
        r"send.{0,20}(otp|pin|cvv)"
    ],

    "Urgent account warning": [
        r"\bimmediately\b",
        r"\bblocked\b",
        r"\bsuspended\b",
        r"account.{0,20}(blocked|suspended)",
        r"kyc.{0,20}(update|expire|pending)"
    ],

    "Prize or lottery offer": [
        r"\blottery\b",
        r"\bwinner\b",
        r"\bprize\b",
        r"claim.{0,20}(reward|prize)"
    ],

    "Fake job offer": [
        r"work from home",
        r"earn.{0,20}(daily|per day)",
        r"job.{0,20}(fee|payment)"
    ],


    "Digital arrest threat": [
        r"digital arrest",
        r"police.{0,20}(case|arrest)",
        r"arrest warrant",
        r"customs.{0,20}(parcel|package)",
        r"\b(cbi|police|customs)\b.{0,80}\b(criminal case|detain|arrest|warrant)\b",
        r"\baadhaar\b.{0,50}\b(criminal case|illegal activity)\b",
        r"\bvideo call\b.{0,50}\b(detain|arrest|criminal case)\b"
    ],


    "Suspicious link": [
        r"https?://\S+",
        r"\bwww\.\S+"
    ]
}


def analyze_message(message):

    if not isinstance(message, str):
        raise ValueError("Message must be text.")

    message = message.strip()

    if not message:
        raise ValueError("Please enter a message.")

    if len(message) > 10000:
        raise ValueError("Message is too long.")

    score = 0
    reasons = []

        # Extract URLs from the message.
    urls = re.findall(
        r"https?://[^\s]+|www\.[^\s]+",
        message,
        re.IGNORECASE
    )
    # Remove punctuation accidentally captured at the end of URLs.
    urls = [url.rstrip(".,!?;:)]}") for url in urls]

    url_results = []

    for extracted_url in urls:
        try:
            url_result = analyze_url(extracted_url)
            url_results.append(url_result)
        except ValueError:
            continue

    # Check each suspicious pattern.
    for category, patterns in RISK_PATTERNS.items():

    # Only detect account verification scams when a link is present.
        if category == "Account verification with link" and not urls:
            continue

        for pattern in patterns:
             if re.search(pattern, message, re.IGNORECASE):
                reasons.append(category)
                break

    # Assign risk points.
    points = {
    "OTP/PIN request": 40,
    "Urgent account warning": 30,
    "Prize or lottery offer": 30,
    "Fake job offer": 30,
    "Digital arrest threat": 50,
    "Suspicious link": 15,
    "Account verification with link": 30

}


    for reason in reasons:
        if reason != "Suspicious link":
            score += points[reason]

    # Add the highest URL risk score and its findings.
    if url_results:
        highest_url_result = max(
            url_results,
            key=lambda result: result["score"]
        )

        score += highest_url_result["score"]

        for reason in highest_url_result["reasons"]:
            if reason not in reasons:
                reasons.append(reason)

                score = min(score, 100)

# Extra risk when a digital-arrest threat demands payment.
    if "Digital arrest threat" in reasons:
        if re.search(
            r"\b(pay|payment|transfer|deposit|send money)\b",
            message,
            re.IGNORECASE
        ):
            score += 20

    score = min(score, 100)


    # Classify risk.
    if score >= 60:
        level = "High"
    elif score >= 30:
        level = "Medium"
    else:
        level = "Low"

    if reasons:
        next_steps = [
            "Do not reply or share OTP, PIN or CVV.",
            "Verify the sender through an official channel.",
            "Do not pay unexpected fees or click suspicious links."
        ]
    else:
        reasons = ["No common suspicious message patterns were detected."]
        next_steps = [
            "Stay careful with unexpected messages.",
            "Never share OTP, PIN or passwords."
        ]

    return {
        "score": score,
        "level": level,
        "reasons": reasons,
        "next_steps": next_steps
    }
