import re
from services.url_checker import analyze_url
from services.database import find_blocked_phrases


# Each category has a score based on the severity of the behaviour.
RISK_POINTS = {
    "OTP/PIN/CVV disclosure request": 60,
    "UPI payment manipulation": 60,
    "Remote access scam": 60,
    "Financial deception": 60,
    "Digital arrest or coercion": 60,
    "Account verification with suspicious link": 30,
    "Urgent account warning": 20,
    "Prize or lottery offer": 30,
    "Fake job or task offer": 35,
    "SIM verification scam": 40,
    "Suspicious social engineering": 30,
    "Courier delivery scam": 60,
    "Fake authority payment demand": 60,
    "Personal information extortion": 60,
    "Utility disconnection scam": 60,
    "Suspicious shopping offer": 60,
    "High-risk task recruitment": 60,
    "Known scam phrase match": 20,
}


def matches(patterns, message):
    return any(
        re.search(pattern, message, re.IGNORECASE)
        for pattern in patterns
    )


def analyze_message(message):

    if not isinstance(message, str):
        raise ValueError("Message must be text.")

    message = message.strip()

    if not message:
        raise ValueError("Please enter a message.")

    if len(message) > 10000:
        raise ValueError("Message is too long.")

    # Check the internal SQLite phrase blocklist.
    blocked_phrase_matches = find_blocked_phrases(message)

    score = 0
    reasons = []

    def add_risk(category):
        if category not in reasons:
            reasons.append(category)

    # 1. Extract URLs without visiting or fetching them.
    urls = re.findall(
        r"https?://[^\s]+|www\.[^\s]+",
        message,
        re.IGNORECASE
    )

    urls = list(dict.fromkeys(
        url.rstrip(".,!?;:)]}") for url in urls
    ))

    url_results = []

    for extracted_url in urls:
        try:
            result = analyze_url(extracted_url)
            url_results.append(result)
        except ValueError:
            continue

    # 2. OTP, PIN and CVV disclosure requests.
    # Merely mentioning these terms is not suspicious.
    credential_patterns = [
        r"\b(?:share|send|tell|provide|reveal|disclose|forward)"
        r"\s+(?:(?:me|us)\s+)?(?:(?:your|the)\s+)?"
        r"(?:(?:bank|upi)\s+)?"
        r"(?:otp|pin|cvv|password|passcode)\b",

        r"\b(?:enter|type)\s+(?:your\s+)?"
        r"(?:otp|pin|cvv)\s+(?:on|into|at)\s+"
        r"(?:this|the)\s+(?:link|website|page)\b",

        r"\b(?:forward|send|share)\b.{0,50}"
        r"\b(?:\d[- ]digit\s+)?(?:otp|verification\s+code|"
        r"sms\s+code)\b",

        r"\b(?:share|send|provide|tell)\b.{0,50}"
        r"\b(?:login\s+)?verification\s+otp\b",

        r"\b(?:sharing|sending|forwarding)\b.{0,50}"
        r"\b(?:your\s+)?(?:login\s+)?"
        r"(?:verification\s+)?(?:otp|code)\b",
    ]

    # Check sentence by sentence so security warnings are not
    # mistaken for requests to disclose credentials.
    sentences = re.split(r"[.!?\n]+", message)

    for sentence in sentences:
        is_safety_warning = re.search(
            r"\b(?:never|don't|do not|must not|should not|"
            r"cannot)\b.{0,40}\b(?:share|send|tell|provide|"
            r"reveal|disclose|forward)\b",
            sentence,
            re.IGNORECASE
        )

        if not is_safety_warning and matches(
            credential_patterns, sentence
        ):
            add_risk("OTP/PIN/CVV disclosure request")
            break

    # 3. UPI payment manipulation.
    upi_patterns = [
        r"\b(?:enter|input)\s+(?:your\s+)?upi\s+pin"
        r".{0,60}\b(?:receive|get|accept)\b",

        r"\b(?:scan|scanning)\b.{0,50}\bqr\b"
        r".{0,50}\b(?:receive|get|claim)\b",

        r"\baccept\s+(?:the\s+)?(?:upi\s+)?"
        r"(?:payment\s+)?request\b",

        r"\b(?:approve|accept)\s+(?:the\s+)?"
        r"(?:collect|payment)\s+request\b",

        r"\b(?:enter|share)\s+(?:your\s+)?upi\s+pin"
        r".{0,60}\b(?:refund|cashback|payment)\b",

        r"\b(?:enter|entering|input|typing)\b.{0,30}"
        r"\bupi\s+pin\b.{0,100}"
        r"\b(?:refund|cashback|receive|earn|get)\b",

        r"\bscan\b.{0,50}\bqr\b.{0,100}"
        r"\b(?:upi\s+pin|refund|cashback|receive\s+money)\b",

        r"\bapprove\b.{0,50}\bupi\b.{0,30}"
        r"\b(?:verification|payment|collect)\s+request\b",

        r"\b(?:cashback|refund|reward)\b.{0,100}"
        r"\b(?:enter|entering|input|typing)\b.{0,30}"
        r"\bupi\s+pin\b",
    ]

    # Check UPI patterns sentence by sentence.
    # A safety warning must not hide a separate scam instruction.
    sentences = re.split(r"[.!?\n]+", message)

    upi_risk_found = False

    for sentence in sentences:
        upi_safety_warning = re.search(
            r"\b(?:never|don't|do not|must not|should not|cannot)\b"
            r".{0,100}\b(?:scan|scanning|enter|entering|input|"
            r"typing|approve|accept)\b",
            sentence,
            re.IGNORECASE
        )

        if not upi_safety_warning and matches(upi_patterns, sentence):
            upi_risk_found = True
            break

    if upi_risk_found:
        add_risk("UPI payment manipulation")

    # 4. Remote access requests combined with financial activity.
    remote_apps = (
        r"\b(?:anydesk|teamviewer|quick.?support|"
        r"air.?droid|remote\s+access|screen\s+sharing)\b"
    )

    remote_context = (
        r"\b(?:bank|banking|refund|payment|account|"
        r"kyc|customer\s+care|verification|transaction|"
        r"upi|card|wallet)\b"
    )

    remote_action = (
        r"\b(?:install|download|open|connect|grant|"
        r"allow|enable|share|use)\b"
    )

    if (
        re.search(remote_apps, message, re.IGNORECASE)
        and re.search(remote_context, message, re.IGNORECASE)
        and (
            re.search(remote_action, message, re.IGNORECASE)
            or re.search(r"\b(?:access|control)\b", message, re.IGNORECASE)
        )
    ):
        add_risk("Remote access scam")

    # 5. Financial deception.
    financial_patterns = [
        r"\bdeposit\b.{0,50}\b(?:receive|get|earn|return)\b"
        r".{0,40}\b(?:guaranteed|profit|return|back)\b",

        r"\b(?:guaranteed|assured)\b.{0,40}"
        r"\b(?:profit|return|income|daily\s+return)\b",

        r"\b(?:withdrawal|withdraw)\b.{0,40}"
        r"\b(?:fee|charge|tax|payment|deposit)\b",

        r"\bpay\b.{0,40}\b(?:withdraw|release)\b"
        r".{0,30}\b(?:profit|money|funds)\b",

        r"\b(?:processing|registration|advance)\s+fee\b"
        r".{0,60}\b(?:loan|job|work|approval|offer)\b",

        r"\b(?:double|triple)\s+(?:your\s+)?money\b",

        r"\b(?:risk.free|guaranteed)\b.{0,50}"
        r"\b(?:investment|trading|crypto|returns?)\b",

        r"\bregistration\s+fee\b.{0,80}"
        r"\b(?:unlock|release|access)\b.{0,40}"
        r"\b(?:task|job|earning)s?\b",
    ]

    if matches(financial_patterns, message):
        add_risk("Financial deception")

    # 6. Fake job and task offers.
    job_patterns = [
        r"\bwork\s+from\s+home\b",
        r"\b(?:part.time|data.entry)\s+job\b",
        r"\bearn\b.{0,40}\b(?:daily|per\s+day)\b",
        r"\b(?:like|rate|review)\s+(?:youtube|videos|hotels|"
        r"products)\b",
        r"\b(?:telegram|whatsapp)\b.{0,50}"
        r"\b(?:task|job|income|commission)\b",
    ]

    if matches(job_patterns, message):
        add_risk("Fake job or task offer")

    # 7. Digital arrest, threats and coercion.
    threat_patterns = [
        r"\bdigital\s+arrest\b",
        r"\barrest\s+warrant\b",
        r"\bpolice\b.{0,40}\b(?:arrest|detain|case|warrant)\b",
        r"\b(?:cbi|customs)\b.{0,60}"
        r"\b(?:criminal\s+case|detain|arrest|warrant)\b",
        r"\baadhaar\b.{0,50}"
        r"\b(?:criminal\s+case|illegal\s+activity)\b",
        r"\bvideo\s+call\b.{0,50}"
        r"\b(?:detain|arrest|criminal\s+case)\b",
        r"\b(?:pay|transfer|deposit)\b.{0,60}"
        r"\b(?:avoid|stop|cancel)\b.{0,30}\b(?:arrest|case)\b",
        r"\b(?:send|pay|transfer)\b.{0,50}"
        r"\b(?:or\s+else|otherwise)\b.{0,30}"
        r"\b(?:photos|contacts|family|police)\b",
    ]

    if matches(threat_patterns, message):
        add_risk("Digital arrest or coercion")

    # 8. Account verification and urgent warnings.
    account_patterns = [
        r"\b(?:account|bank|kyc)\b.{0,50}"
        r"\b(?:verify|verification|restricted|suspended|blocked)\b",
        r"\b(?:verify|verification)\b.{0,50}\b(?:identity|kyc)\b",
    ]

    if urls and matches(account_patterns, message):
        add_risk("Account verification with suspicious link")

    urgent_patterns = [
        r"\baccount\b.{0,30}\b(?:blocked|suspended|closed)\b",
        r"\b(?:kyc|account)\b.{0,30}"
        r"\b(?:expire|expired|deactivated|suspended)\b",
        r"\b(?:immediately|urgent)\b.{0,40}"
        r"\b(?:verify|update|pay|click|respond)\b",

        r"\bwithin\s+\d+\s+(?:minutes?|hours?)\b.{0,80}"
        r"\b(?:net\s+banking|account)\b.{0,30}"
        r"\b(?:blocked|suspended)\b",
    ]

    if matches(urgent_patterns, message):
        add_risk("Urgent account warning")

    # 9. Prize and lottery scams.
    prize_patterns = [
        r"\b(?:lottery|winner|prize)\b",
        r"\bclaim\b.{0,30}\b(?:reward|prize|cashback)\b",
        r"\byou\s+have\s+won\b",
    ]

    if matches(prize_patterns, message):
        add_risk("Prize or lottery offer")

    # 10. SIM and telecom verification scams.
    sim_patterns = [
        r"\b(?:sim|mobile)\b.{0,40}"
        r"\b(?:deactivat|suspend|block|disconnect)\w*\b",
        r"\b(?:share|send|reply\s+with)\b.{0,30}"
        r"\b(?:sim\s+number|verification\s+code|sms\s+code)\b",
        r"\be.?kyc\b.{0,40}\b(?:sim|mobile|deactivat)\w*\b",
    ]

    if matches(sim_patterns, message):
        add_risk("SIM verification scam")

    # 11. Suspicious social engineering.
    social_patterns = [
        r"\bnew\s+(?:number|account)\b.{0,60}"
        r"\b(?:emergency|urgent|hospital|money)\b",

        r"\b(?:upi\s+limit|bank\s+limit)\b.{0,50}"
        r"\b(?:send|transfer|pay)\b",

        r"\b(?:lost|changed)\s+(?:my\s+)?phone\b"
        r".{0,60}\b(?:send|transfer|money)\b",
    ]

    if matches(social_patterns, message):
        add_risk("Suspicious social engineering")

    # 12. Courier impersonation and parcel scams.
    courier_patterns = [
        r"\b(?:courier|parcel|delivery)\b.{0,60}"
        r"\b(?:hold|held|wrong\s+address|reattempt|"
        r"undelivered|verification)\b",

        r"\b(?:parcel|courier|delivery)\b.{0,80}"
        r"\b(?:customer\s+care|remote\s+support)\b"
        r".{0,80}\b(?:fee|payment|verification|install)\b",

        r"\b(?:parcel|courier|delivery|order)\b.{0,100}"
        r"\b(?:release|reschedule|reattempt)\b"
        r".{0,80}\b(?:fee|payment|pay)\b",
    ]

    courier_context = (
        r"\b(?:remote\s+support|anydesk|teamviewer|"
        r"verification\s+fee|customer\s+care|"
        r"release\s+fee|reschedule|reattempt)\b"
    )

    if (
        matches(courier_patterns, message)
        and re.search(courier_context, message, re.IGNORECASE)
    ):
        add_risk("Courier delivery scam")

    # 13. Fake government or RBI verification payments.
    authority_patterns = [
        r"\b(?:rbi|reserve\s+bank)\b.{0,100}"
        r"\b(?:verification|investigation|legal\s+clearance)\b",

        r"\btransfer\b.{0,60}\b(?:bank\s+balance|"
        r"money|funds)\b.{0,80}"
        r"\b(?:verification\s+account|rbi\s+account)\b",
    ]

    if matches(authority_patterns, message):
        add_risk("Fake authority payment demand")

    # 14. Extortion involving personal information.
    extortion_patterns = [
        r"\b(?:send|share|publish|expose|leak)\b.{0,60}"
        r"\b(?:photos|pictures|contacts|phonebook)\b",

        r"\b(?:photos|pictures|contacts|phonebook)\b"
        r".{0,60}\b(?:everyone|all\s+contacts|public)\b",
    ]

    if matches(extortion_patterns, message):
        add_risk("Personal information extortion")

    # 15. Electricity and utility disconnection scams.
    utility_patterns = [
        r"\b(?:electricity|power)\b.{0,100}"
        r"\b(?:disconnected|disconnection|cut\s+off)\b",

        r"\b(?:electricity|power)\b.{0,100}"
        r"\b(?:bill|payment)\b.{0,80}"
        r"\b(?:pay\s+now|payment\s+link|click\s+here)\b",
    ]

    utility_pressure = (
        r"\b(?:tonight|immediately|urgent|final\s+warning|"
        r"disconnected|disconnection|cut\s+off)\b"
    )

    if (
        urls
        and matches(utility_patterns, message)
        and re.search(utility_pressure, message, re.IGNORECASE)
    ):
        add_risk("Utility disconnection scam")

    # 16. Fake shopping and advance-payment scams.
    shopping_patterns = [
        r"\b(?:iphone|smartphone|laptop|mobile|"
        r"electronics)\b.{0,100}"
        r"\b(?:90%|95%|80%|huge\s+discount|"
        r"massive\s+discount)\b",

        r"\b(?:90%|95%|80%)\b.{0,80}"
        r"\b(?:discount|off)\b",
    ]

    advance_payment = (
        r"\b(?:pay|transfer|send)\b.{0,50}"
        r"\b(?:advance|upi|deposit|payment)\b"
    )

    if (
        urls
        and matches(shopping_patterns, message)
        and re.search(advance_payment, message, re.IGNORECASE)
    ):
        add_risk("Suspicious shopping offer")

    # 17. High-risk task recruitment.
    task_recruitment_patterns = [
        r"\b(?:like|rate|review)\b.{0,60}"
        r"\b(?:youtube|videos|hotels|products)\b"
        r".{0,100}\b(?:telegram|whatsapp)\b",

        r"\b(?:telegram|whatsapp)\b.{0,80}"
        r"\b(?:daily\s+earnings|daily\s+income|"
        r"task\s+earnings)\b",
    ]

    task_abuse_pattern = (
        r"\b(?:like|liking|rate|rating|review|reviewing)\b.{0,100}"
        r"\b(?:youtube|videos|hotels|products)\b"
    )

    has_messaging_platform = re.search(
        r"\b(?:telegram|whatsapp)\b", message, re.IGNORECASE
    )

    has_daily_earnings = re.search(
        r"\bearn\b.{0,40}\b(?:daily|per\s+day)\b",
        message,
        re.IGNORECASE
    )

    if (
        re.search(task_abuse_pattern, message, re.IGNORECASE)
        and has_messaging_platform
        and has_daily_earnings
    ):
        add_risk("High-risk task recruitment")

    if matches(task_recruitment_patterns, message):
        add_risk("High-risk task recruitment")

    # Add one risk category if any known scam phrases are found.
    if blocked_phrase_matches:
        add_risk("Known scam phrase match")

    # 18. Calculate message risk.
    for reason in reasons:
        score += RISK_POINTS[reason]

    # 19. Add the highest URL risk score.
    # Do not add scores from every URL; this avoids excessive stacking.
    if url_results:
        highest_url_result = max(
            url_results,
            key=lambda result: result["score"]
        )

        score += highest_url_result["score"]

        for reason in highest_url_result["reasons"]:
            if reason not in reasons:
                reasons.append(reason)

    # Explain which blocklisted phrases were detected.
    for match in blocked_phrase_matches[:3]:
        phrase_reason = (
            f"Known scam phrase detected: '{match['phrase']}'."
        )

        if phrase_reason not in reasons:
            reasons.append(phrase_reason)

    score = min(score, 100)

    # 20. Classify risk.
    if score >= 60:
        level = "High"
    elif score >= 30:
        level = "Medium"
    else:
        level = "Low"

    # 21. Provide response guidance.
    if reasons:
        next_steps = [
            "Do not share OTP, PIN, CVV or passwords.",
            "Verify the sender through an official channel.",
            "Do not approve unexpected UPI requests or payments.",
            "Do not install remote-access apps at an unknown person's request.",
            "If money has been lost, contact your bank immediately and call 1930."
        ]
    else:
        reasons = [
            "No common suspicious message patterns were detected."
        ]

        next_steps = [
            "Stay careful with unexpected messages.",
            "Never share OTP, PIN or passwords.",
            "Verify unusual payment requests independently."
        ]

    return {
        "score": score,
        "level": level,
        "reasons": reasons,
        "next_steps": next_steps
    }