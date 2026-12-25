"""Build an RBI-aware emergency plan for a suspected payment fraud.

The service has no Flask dependency and does not persist incident data. Naive
datetimes are interpreted as India Standard Time (IST). Aware datetimes are
converted to IST before comparing them with the 1 January 2027 cutoff.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_RBI_CUTOFF = datetime(2027, 1, 1)
_COMPENSATION_END = datetime(2028, 1, 1)
_MAX_FRAUD_TYPE_LENGTH = 80
_MAX_PAYMENT_METHOD_LENGTH = 40
_MAX_BANK_CATEGORY_LENGTH = 40
_MAX_DATETIME_LENGTH = 64
_DATETIME_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}"
    r"(?::\d{2}(?:\.\d{1,6})?)?"
    r"(?:Z|[+-]\d{2}:\d{2})?$"
)

_BANK_CATEGORIES = {
    "commercial_bank": {
        "label": "Commercial Bank",
        "title": "Reserve Bank of India (Commercial Banks - Responsible Business Conduct) Third Amendment Directions, 2026",
        "number": "RBI/2026-27/167; DOR.MCS.REC.No.130/01-01-032/2026-27",
    },
    "small_finance_bank": {
        "label": "Small Finance Bank",
        "title": "Reserve Bank of India (Small Finance Banks - Responsible Business Conduct) Third Amendment Directions, 2026",
        "number": "RBI/2026-27/168; DOR.MCS.REC.No.131/01-01-033/2026-27",
    },
    "payments_bank": {
        "label": "Payments Bank",
        "title": "Reserve Bank of India (Payments Banks - Responsible Business Conduct) Second Amendment Directions, 2026",
        "number": "RBI/2026-27/169; DOR.MCS.REC.No.132/01-01-034/2026-27",
    },
    "local_area_bank": {
        "label": "Local Area Bank",
        "title": "Reserve Bank of India (Local Area Banks - Responsible Business Conduct) Third Amendment Directions, 2026",
        "number": "RBI/2026-27/170; DOR.MCS.REC.No.133/01-01-035/2026-27",
    },
    "regional_rural_bank": {
        "label": "Regional Rural Bank",
        "title": "Reserve Bank of India (Regional Rural Banks - Responsible Business Conduct) Third Amendment Directions, 2026",
        "number": "RBI/2026-27/171; DOR.MCS.REC.No.134/01-01-036/2026-27",
    },
}

_CATEGORY_ALIASES = {
    "commercial": "commercial_bank",
    "commercial bank": "commercial_bank",
    "commercial banks": "commercial_bank",
    "scheduled commercial bank": "commercial_bank",
    "sfb": "small_finance_bank",
    "small finance bank": "small_finance_bank",
    "small finance banks": "small_finance_bank",
    "pb": "payments_bank",
    "payment bank": "payments_bank",
    "payments bank": "payments_bank",
    "payments banks": "payments_bank",
    "rrb": "regional_rural_bank",
    "regional rural bank": "regional_rural_bank",
    "regional rural banks": "regional_rural_bank",
    "lab": "local_area_bank",
    "local area bank": "local_area_bank",
    "local area banks": "local_area_bank",
}

_PAYMENT_METHODS = {
    "upi": "upi",
    "unified payments interface": "upi",
    "debit card": "debit_card",
    "debit cards": "debit_card",
    "credit card": "credit_card",
    "credit cards": "credit_card",
    "card": "card",
    "net banking": "net_banking",
    "internet banking": "net_banking",
    "online banking": "net_banking",
    "mobile wallet": "mobile_wallet",
    "wallet": "mobile_wallet",
    "bank transfer": "bank_transfer",
    "neft": "bank_transfer",
    "rtgs": "bank_transfer",
    "imps": "bank_transfer",
}

_FRAUD_TYPES = {
    "phishing": "phishing",
    "phishing scam": "phishing",
    "social engineering": "social_engineering",
    "impersonation": "impersonation",
    "account takeover": "account_takeover",
    "malware": "malware",
    "remote access scam": "remote_access",
    "unauthorized transaction": "unauthorized_transaction",
    "unauthorised transaction": "unauthorized_transaction",
    "card fraud": "card_fraud",
    "upi fraud": "upi_fraud",
}


class EmergencyResponseDataError(RuntimeError):
    """Raised when required Golden Hour JSON data is missing or malformed."""


def _clean_text(value: Any, maximum: int, field_name: str, errors: list[str]) -> str | None:
    """Validate a bounded text input and return its trimmed value."""
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{field_name} is required and must be text.")
        return None
    cleaned = value.strip()
    if len(cleaned) > maximum:
        errors.append(f"{field_name} must be {maximum} characters or fewer.")
        return None
    return cleaned


def _normalize_choice(value: str | None, choices: dict[str, str]) -> str | None:
    """Match only exact, documented aliases; unknown text remains generic."""
    if value is None:
        return None
    key = " ".join(value.lower().replace("_", " ").split())
    return choices.get(key)


def _parse_transaction_datetime(value: Any) -> datetime | None:
    """Parse a strict ISO datetime; naive values are interpreted as IST."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip() and len(value.strip()) <= _MAX_DATETIME_LENGTH:
        text = value.strip()
        if not _DATETIME_PATTERN.fullmatch(text):
            return None
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None

    if parsed.tzinfo is not None:
        # India uses fixed UTC+05:30, so this does not need a tzdata package.
        try:
            india_timezone = timezone(timedelta(hours=5, minutes=30))
            return parsed.astimezone(india_timezone).replace(tzinfo=None)
        except (OverflowError, ValueError):
            return None
    return parsed


def validate_inputs(
    fraud_type: Any,
    payment_method: Any,
    transaction_datetime: Any,
    bank_category: Any = None,
) -> dict[str, Any]:
    """Validate inputs and normalize known fraud, method and bank labels.

    Unknown fraud types and payment methods are accepted as unspecified and
    receive generic guidance. Unknown bank categories are validation errors,
    because choosing a regulatory instrument from an unknown category is unsafe.
    """
    errors: list[str] = []
    clean_fraud = _clean_text(fraud_type, _MAX_FRAUD_TYPE_LENGTH, "fraud_type", errors)
    clean_method = _clean_text(payment_method, _MAX_PAYMENT_METHOD_LENGTH, "payment_method", errors)

    parsed_datetime = _parse_transaction_datetime(transaction_datetime)
    if parsed_datetime is None:
        errors.append(
            "transaction_datetime must be a valid ISO date and time, such as 2026-12-24T14:30:00."
        )

    normalized_category = None
    if bank_category is not None:
        clean_category = _clean_text(
            bank_category, _MAX_BANK_CATEGORY_LENGTH, "bank_category", errors
        )
        if clean_category is not None:
            normalized_category = _normalize_choice(clean_category, _CATEGORY_ALIASES)
            if normalized_category is None:
                errors.append("bank_category is not one of the supported RBI bank categories.")

    return {
        "valid": not errors,
        "errors": errors,
        "normalized": {
            "fraud_type": _normalize_choice(clean_fraud, _FRAUD_TYPES),
            "payment_method": _normalize_choice(clean_method, _PAYMENT_METHODS),
            "transaction_datetime": parsed_datetime,
            "bank_category": normalized_category,
        },
    }


def _load_json(filename: str) -> dict[str, Any]:
    """Load a JSON object or raise a controlled service-data exception."""
    path = _DATA_DIR / filename
    try:
        with path.open("r", encoding="utf-8-sig") as data_file:
            content = json.load(data_file)
    except FileNotFoundError as exc:
        raise EmergencyResponseDataError(f"Required emergency-response data is missing: {filename}.") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise EmergencyResponseDataError(f"Required emergency-response data is unreadable: {filename}.") from exc

    if not isinstance(content, dict):
        raise EmergencyResponseDataError(f"Emergency-response data must be a JSON object: {filename}.")
    return content


def _load_resources() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load and validate the step list and evidence checklist as a unit."""
    guide = _load_json("golden_hour.json")
    checklist_data = _load_json("checklist_letter.json")
    raw_steps = guide.get("steps")
    if not isinstance(raw_steps, list):
        raise EmergencyResponseDataError("Golden Hour data must contain a steps list.")

    steps_by_number: dict[int, dict[str, Any]] = {}
    for item in raw_steps:
        if not isinstance(item, dict):
            raise EmergencyResponseDataError("Every Golden Hour step must be a JSON object.")
        number = item.get("step")
        title = item.get("title")
        action = item.get("action")
        if not isinstance(number, int) or not isinstance(title, str) or not title.strip():
            raise EmergencyResponseDataError("Every Golden Hour step needs an integer step and a title.")
        if number in steps_by_number:
            raise EmergencyResponseDataError("Golden Hour data contains duplicate step numbers.")
        if not isinstance(action, str) or not action.strip():
            raise EmergencyResponseDataError("Every Golden Hour step needs a non-empty text action.")
        steps_by_number[number] = dict(item)

    required_steps = (1, 2, 3, 4, 5)
    if any(number not in steps_by_number for number in required_steps):
        raise EmergencyResponseDataError("Golden Hour data is missing one or more required emergency steps.")
    expected_titles = {
        1: "Call Your Bank",
        2: "Report the Fraud",
        3: "Secure Your Accounts",
        4: "Preserve Evidence",
        5: "Follow Up",
    }
    if any(steps_by_number[number]["title"].strip() != title for number, title in expected_titles.items()):
        raise EmergencyResponseDataError("Golden Hour data has an unexpected emergency step title.")

    checklist = checklist_data.get("evidence_checklist")
    if (
        not isinstance(checklist, dict)
        or not isinstance(checklist.get("items"), list)
        or not checklist["items"]
    ):
        raise EmergencyResponseDataError("Checklist data must contain an evidence checklist with an items list.")
    for item in checklist["items"]:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("label"), str)
            or not item["label"].strip()
        ):
            raise EmergencyResponseDataError("Every evidence checklist item must be an object with a text label.")

    return [steps_by_number[number] for number in required_steps], checklist


def _security_action(baseline_action: str, payment_method: str | None, fraud_type: str | None) -> str:
    """Keep applicable JSON baseline actions and append targeted guidance."""
    baseline_parts = [part.strip().rstrip(".") for part in baseline_action.split(",")]
    selected_parts: list[str] = []
    for part in baseline_parts:
        lower_part = part.lower()
        if "password" in lower_part or "email" in lower_part:
            selected_parts.append(part)
        elif "card" in lower_part and payment_method in {"card", "debit_card", "credit_card"}:
            selected_parts.append(part)
        elif "upi" in lower_part and payment_method in {"upi", "upi_fraud"}:
            selected_parts.append(part)
        elif "session" in lower_part or "two-factor" in lower_part:
            selected_parts.append(part)

    selected_parts.extend(
        [
            "Review recent activity and linked accounts for further unauthorised changes",
            "Secure the email account if it can access or recover the affected financial account",
        ]
    )

    method_actions = {
        "upi": "Secure UPI access and revoke suspicious mandates or sessions using official bank/app controls",
        "upi_fraud": "Secure UPI access and revoke suspicious mandates or sessions using official bank/app controls",
        "card": "Ask the card issuer to block or replace the affected card and dispute the transaction",
        "debit_card": "Ask the card issuer to block or replace the affected debit card and dispute the transaction",
        "credit_card": "Ask the card issuer to block or replace the affected credit card and dispute the transaction",
        "net_banking": "Ask the bank to secure online banking access and revoke unknown sessions",
        "mobile_wallet": "Ask the wallet provider and linked bank to secure the wallet and linked payment instruments",
        "bank_transfer": "Ask the bank to secure the debited account and review linked transfer access",
    }
    method_action = method_actions.get(payment_method)
    if method_action:
        selected_parts.append(method_action)

    if fraud_type in {"phishing", "social_engineering", "impersonation"}:
        selected_parts.append("Do not share any further OTP, PIN, password, CVV, or remote-access code")
    elif fraud_type in {"account_takeover", "malware", "remote_access"}:
        selected_parts.append("From a trusted device, change compromised credentials and remove suspicious apps or access")

    return ". ".join(selected_parts) + "."


def _compensation_guidance() -> dict[str, Any]:
    """Return conditional terms after a covered Direction and date are established."""
    return {
        "conditional": True,
        "summary": (
            "If the case meets the relevant Direction's requirements, compensation may be 85% of net loss "
            "or ₹25,000, whichever is less. The bank must assess the claim; compensation is not guaranteed."
        ),
        "eligibility": [
            "Bona fide individual victim, including a sole proprietor.",
            "Gross loss up to ₹50,000 in a case eligible under the relevant Direction's customer-negligence compensation category.",
            "Bona fide loss must be established under the bank's policy.",
            "Report the fraudulent transaction to both the bank and 1930 or cybercrime.gov.in within 5 calendar days from occurrence.",
            "Available once during the victim's lifetime; net loss is calculated after recoveries.",
            "The relevant 2026 Direction applies to transactions on or after 1 January 2027. Separately, its compensation clause limits payable losses to fraudulent EBTs occurring up to one year from the Direction's effective date.",
            "Any payment remains subject to the bank's assessment, applicable eligibility requirements, and all other conditions in the relevant RBI Direction.",
        ],
    }


def _rbi_guidance(transaction_time: datetime | None, bank_category: str | None) -> dict[str, Any]:
    """Build liability guidance for the transaction date and confirmed category."""
    if transaction_time is None:
        return {
            "regime": "undetermined",
            "message": "Provide a valid transaction date and time to identify the date-based framework. Report immediately; do not wait to determine the framework.",
            "applicable_direction": None,
            "conditions": [],
            "compensation": None,
        }

    if transaction_time < _RBI_CUTOFF and bank_category is None:
        return {
            "regime": "before_2027_category_unknown",
            "message": "This transaction predates 1 January 2027, but the bank category is unknown. The 2017 circular does not name every bank category, so confirm the applicable liability position with the bank or an official RBI Direction. Report immediately.",
            "applicable_direction": None,
            "conditions": ["This service does not select a pre-2027 liability rule until the bank category is known."],
            "compensation": None,
        }

    if transaction_time < _RBI_CUTOFF and bank_category == "local_area_bank":
        return {
            "regime": "before_2027_category_unconfirmed",
            "message": "This transaction predates 1 January 2027 and the bank is identified as a Local Area Bank. The 2017 circular does not list Local Area Banks in its addressees. Confirm the applicable liability position with the bank or an applicable official RBI Direction. Report immediately.",
            "applicable_direction": None,
            "conditions": ["This service does not assign a pre-2027 RBI liability rule to a Local Area Bank."],
            "compensation": None,
        }

    if transaction_time < _RBI_CUTOFF:
        return {
            "regime": "before_2027",
            "message": (
                "The transaction predates 1 January 2027. Under the earlier RBI customer-liability framework, "
                "bank-caused negligence or deficiency gives zero liability. For a third-party breach, the "
                "three-working-day zero-liability period is counted from receiving the bank's communication. "
                "Reporting in 4–7 working days can result in capped liability; beyond seven working days, "
                "the bank's Board-approved policy applies. Customer negligence can leave the customer "
                "responsible for loss until the bank is notified."
            ),
            "applicable_direction": {
                "title": "Customer Protection – Limiting Liability of Customers in Unauthorised Electronic Banking Transactions",
                "number": "RBI/2017-18/15; DBR.No.Leg.BC.78/09.07.005/2017-18",
            },
            "conditions": [
                "For third-party breach, report within 3 working days of receiving the bank's transaction communication for zero liability under the 2017 circular.",
                "For third-party breach reported in 4–7 working days after that communication, the earlier capped-liability table applies.",
                "For third-party breach reported after 7 working days, the bank's Board-approved policy applies.",
                "If customer negligence caused the loss, the customer bears loss until reporting to the bank; later unauthorised transactions are borne by the bank.",
            ],
            "compensation": None,
        }

    if bank_category is None:
        return {
            "regime": "from_2027_category_unknown",
            "message": "The transaction is on or after 1 January 2027, but the bank category is unknown. The final 2026 Directions are category-specific; confirm the bank category before identifying its instrument. Report immediately.",
            "applicable_direction": None,
            "conditions": [
                "Report to the bank immediately. The five-calendar-day third-party-breach condition and the bank-negligence liability protection are conditional on an applicable RBI Direction covering this institution and transaction; this service cannot determine that coverage while the bank category or Direction is unknown.",
                "Confirm the applicable Direction and liability position with the bank. Compensation applicability cannot be determined while coverage is unknown; customer-negligence and compensation rules depend on the applicable Direction and its eligibility requirements.",
            ],
            "compensation": None,
        }

    direction = _BANK_CATEGORIES[bank_category]
    compensation_in_period = transaction_time < _COMPENSATION_END
    compensation_boundary = transaction_time.date() == _COMPENSATION_END.date()
    if compensation_boundary:
        compensation_limit_condition = (
            "The transaction falls on the one-year anniversary date. The RBI Direction states that losses "
            "must arise from fraudulent EBTs occurring up to one year from the effective date, but this "
            "service does not decide the anniversary-day boundary; confirm applicability with the bank."
        )
    else:
        compensation_limit_condition = (
            "The applicable Direction limits compensation to losses on fraudulent EBTs occurring up to one year "
            "from its effective date. This transaction date is outside the period for which this service presents "
            "possible compensation; confirm any boundary question with the bank."
        )
    return {
        "regime": "from_2027",
        "message": f"The transaction is on or after 1 January 2027. The final RBI Directions for {direction['label']} apply, subject to the facts and the bank's assessment.",
        "applicable_direction": direction,
        "conditions": [
            "Third-party breach: zero liability and reversal if reported to the bank within 5 calendar days from occurrence; after 5 calendar days, liability follows the bank's policy.",
            "Bank negligence or deficiency: zero liability and reversal, whether or not reported by the customer.",
            "Customer negligence: customer liability runs until reporting to the bank, subject to conditional compensation eligibility; unauthorised transactions occurring after the report are borne by the bank.",
            "The bank bears the burden of proving customer liability.",
        ] + ([] if compensation_in_period else [compensation_limit_condition]),
        "compensation": _compensation_guidance() if compensation_in_period else None,
    }


def generate_emergency_response(
    fraud_type: Any,
    payment_method: Any,
    transaction_datetime: Any,
    bank_category: Any = None,
) -> dict[str, Any]:
    """Return tailored emergency steps and date/category-aware RBI guidance.

    ``transaction_datetime`` must include a time. Naive timestamps are treated
    as IST. Invalid inputs yield validation errors and safe emergency steps;
    invalid service JSON raises :class:`EmergencyResponseDataError`.
    """
    validation = validate_inputs(fraud_type, payment_method, transaction_datetime, bank_category)
    normalized = validation["normalized"]
    steps, evidence_checklist = _load_resources()

    for step in steps:
        if step["step"] == 1:
            step["action"] += " Use the bank's official app, website, card, statement, or known helpline; do not rely on contact details sent by a suspected fraudster."
        elif step["step"] == 2:
            step["action"] = (
                "Call 1930 immediately, then visit https://cybercrime.gov.in/ and complete or track the report as instructed. "
                "This does not replace reporting the transaction to your bank."
            )
        elif step["step"] == 3:
            step["action"] = _security_action(
                step["action"], normalized["payment_method"], normalized["fraud_type"]
            )

    transaction_time = normalized["transaction_datetime"]
    return {
        "valid": validation["valid"],
        "validation": {"errors": validation["errors"]},
        "incident": {
            "fraud_type": normalized["fraud_type"],
            "payment_method": normalized["payment_method"],
            "transaction_datetime": transaction_time.isoformat() if transaction_time else None,
            "bank_category": normalized["bank_category"],
        },
        "steps": steps,
        "rbi_guidance": _rbi_guidance(transaction_time, normalized["bank_category"]),
        "evidence_checklist": evidence_checklist,
        "warning": "Liability and any compensation depend on the facts, applicable final RBI Direction, bank category, reporting times, and bank assessment. No recovery, refund, or zero-liability outcome is guaranteed.",
    }
