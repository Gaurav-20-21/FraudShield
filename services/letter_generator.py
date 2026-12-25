"""Generate an editable bank complaint letter and an in-memory PDF copy.

Public API:
    generate_complaint_letter(details: Mapping[str, Any]) -> str
    generate_pdf_from_text(letter_text: str) -> bytes
    generate_complaint_pdf(details: Mapping[str, Any]) -> bytes

PDF generation uses ReportLab when installed. Complaint contents and PDFs are
kept in memory only; this module does not log or persist customer data.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape


_TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "data" / "checklist_letter.json"
_MAX_LENGTHS = {
    "customer_name": 120,
    "bank_name": 160,
    "masked_account": 40,
    "transaction_date": 60,
    "amount": 40,
    "utr_id": 100,
    "incident_summary": 3000,
    "contact_details": 240,
}
_SENSITIVE_KEY_MARKERS = (
    "otp",
    "pin",
    "cvv",
    "password",
    "passcode",
    "credential",
    "secret",
    "securitycode",
)
_CREDENTIAL_ASSIGNMENT = re.compile(
    r"(?i)\b(?:otp|(?:upi|atm)?\s*pin|cvv(?:2)?|password|passcode)\b"
    r"\s*(?::|=)\s*\S+|"
    r"\b(?:otp|(?:upi|atm)?\s*pin|cvv(?:2)?)\s+\d{3,}"
)


class LetterInputError(ValueError):
    """Raised when details are missing, invalid, too long, or unsafe."""


class LetterTemplateError(RuntimeError):
    """Raised when the existing complaint-letter JSON template is unusable."""


class LetterPdfDependencyError(RuntimeError):
    """Raised when PDF generation is requested but ReportLab is not installed."""


def _contains_sensitive_key(value: Any, path: str = "details") -> str | None:
    """Return the path of a credential field, including inside nested objects."""
    if isinstance(value, Mapping):
        for key, nested_value in value.items():
            key_text = str(key)
            split_camel_case = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key_text)
            key_parts = re.findall(r"[a-z0-9]+", split_camel_case.lower())
            key_tokens = set(key_parts)
            compact_key = "".join(key_parts)
            is_sensitive = bool(key_tokens.intersection(_SENSITIVE_KEY_MARKERS)) or any(
                compact_key.endswith(marker)
                for marker in _SENSITIVE_KEY_MARKERS
            )
            if is_sensitive:
                return f"{path}.{key_text}"
            nested_path = _contains_sensitive_key(nested_value, f"{path}.{key_text}")
            if nested_path:
                return nested_path
    elif isinstance(value, (list, tuple)):
        for index, nested_value in enumerate(value):
            nested_path = _contains_sensitive_key(nested_value, f"{path}[{index}]")
            if nested_path:
                return nested_path
    return None


def _clean_text(details: Mapping[str, Any], field: str, *, required: bool = True) -> str:
    """Validate and normalize a bounded text field without echoing errors."""
    value = details.get(field)
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise LetterInputError(f"{field} must be text.")
    cleaned = value.strip()
    if required and not cleaned:
        raise LetterInputError(f"{field} is required.")
    maximum = _MAX_LENGTHS[field]
    if len(cleaned) > maximum:
        raise LetterInputError(f"{field} must be {maximum} characters or fewer.")
    # Remove NUL and non-printing controls while retaining paragraph breaks.
    cleaned = "".join(
        character
        for character in cleaned
        if character in "\n\r\t" or ord(character) >= 32
    )
    if field != "incident_summary":
        cleaned = re.sub(r"[\r\n\t]+", " ", cleaned)
    return cleaned


def _mask_account_number(value: str) -> str:
    """Mask the account number so the generated letter reveals at most 4 digits."""
    digits = re.sub(r"\D", "", value)
    has_mask = bool(re.search(r"[*xX#•]", value))
    if not digits or (len(digits) < 5 and not has_mask):
        raise LetterInputError("masked_account must contain an account suffix and be maskable.")
    suffix = digits[-4:]
    hidden_count = max(4, len(digits) - len(suffix))
    return ("*" * hidden_count) + suffix


def _validate_amount(value: Any) -> str:
    """Return a positive, finite amount formatted for the letter."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise LetterInputError("amount must be a positive number or numeric text.")
    raw_value = str(value).strip()
    if not raw_value or len(raw_value) > _MAX_LENGTHS["amount"]:
        raise LetterInputError("amount is missing or too long.")
    try:
        amount = Decimal(raw_value)
    except InvalidOperation as exc:
        raise LetterInputError("amount must be a valid positive number.") from exc
    if not amount.is_finite() or amount <= 0 or amount > Decimal("999999999999999.99"):
        raise LetterInputError("amount must be a positive finite value within the supported range.")
    return format(amount, ",.2f")


def _redact_account_in_text(text: str, digits: str, masked_account: str) -> str:
    """Redact an unmasked account sequence if the user repeated it in text."""
    if len(digits) < 5:
        return text
    pattern = r"(?<!\d)" + r"[\s,-]*".join(re.escape(digit) for digit in digits) + r"(?!\d)"
    return re.sub(pattern, masked_account, text)


def _validated_details(details: Mapping[str, Any]) -> dict[str, str]:
    """Return normalized safe fields or raise LetterInputError."""
    if not isinstance(details, Mapping):
        raise LetterInputError("details must be a mapping of field names to values.")
    sensitive_path = _contains_sensitive_key(details)
    if sensitive_path:
        raise LetterInputError("Sensitive authentication fields are not accepted.")

    normalized = {
        "customer_name": _clean_text(details, "customer_name"),
        "bank_name": _clean_text(details, "bank_name"),
        "transaction_date": _clean_text(details, "transaction_date"),
        "amount": _validate_amount(details.get("amount")),
        "utr_id": _clean_text(details, "utr_id"),
        "incident_summary": _clean_text(details, "incident_summary"),
        "contact_details": _clean_text(details, "contact_details", required=False),
    }
    raw_account = _clean_text(details, "masked_account")
    account_digits = re.sub(r"\D", "", raw_account)
    normalized["masked_account"] = _mask_account_number(raw_account)

    if _CREDENTIAL_ASSIGNMENT.search(normalized["incident_summary"]):
        raise LetterInputError("Incident description appears to contain an authentication credential; remove it.")
    if normalized["contact_details"] and _CREDENTIAL_ASSIGNMENT.search(normalized["contact_details"]):
        raise LetterInputError("Contact details must not contain authentication credentials.")

    normalized["incident_summary"] = _redact_account_in_text(
        normalized["incident_summary"], account_digits, normalized["masked_account"]
    )
    normalized["contact_details"] = _redact_account_in_text(
        normalized["contact_details"], account_digits, normalized["masked_account"]
    )
    return normalized


def _load_letter_template() -> tuple[dict[str, Any], str]:
    """Load the original template and its security warning from project JSON."""
    try:
        with _TEMPLATE_PATH.open("r", encoding="utf-8-sig") as template_file:
            data = json.load(template_file)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LetterTemplateError("The bank complaint letter template could not be loaded.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("bank_complaint_letter"), dict):
        raise LetterTemplateError("The bank complaint letter template data is malformed.")
    letter_data = data["bank_complaint_letter"]
    template = letter_data.get("template")
    if not isinstance(template, str) or not template.strip():
        raise LetterTemplateError("The bank complaint letter template is missing its text template.")
    return letter_data, template


def generate_complaint_letter(details: Mapping[str, Any]) -> str:
    """Return a complete editable plain-text bank complaint letter.

    Required keys: ``customer_name``, ``bank_name``, ``masked_account``,
    ``transaction_date``, ``amount``, ``utr_id``, and ``incident_summary``.
    Optional key: ``contact_details``. Complete account numbers are masked in
    output; sensitive credential fields and credential-like values are rejected.
    """
    normalized = _validated_details(details)
    letter_data, template = _load_letter_template()
    placeholders = {
        "{{customer_name}}": normalized["customer_name"],
        "{{bank_name}}": normalized["bank_name"],
        "{{masked_account}}": normalized["masked_account"],
        "{{transaction_date}}": normalized["transaction_date"],
        "{{amount}}": normalized["amount"],
        "{{utr_id}}": normalized["utr_id"],
        "{{incident_summary}}": normalized["incident_summary"],
    }
    letter = template
    for placeholder, replacement in placeholders.items():
        letter = letter.replace(placeholder, replacement)

    letter = letter.replace(
        "I request you to:",
        "I request you to register this report as a complaint and:",
    )
    letter = letter.replace(
        "5. Inform me about further actions required from my side.",
        "5. Inform me about further actions required from my side.\n"
        "6. Assess and communicate any remedy available under applicable RBI customer-protection rules, based on the facts and your investigation.",
    )
    if normalized["contact_details"]:
        contact_line = f"\nContact details: {normalized['contact_details']}\n"
        letter = letter.replace("\nIncident Summary:\n", contact_line + "\nIncident Summary:\n")

    # Keep the template's subject as the single canonical subject heading.
    return _ensure_subject(letter_data, letter)


def _ensure_subject(letter_data: Mapping[str, Any], letter: str) -> str:
    """Return the template letter without duplicating its existing subject."""
    subject = letter_data.get("subject")
    if not isinstance(subject, str) or not subject.strip():
        raise LetterTemplateError("The bank complaint letter template has no subject.")
    if f"Subject: {subject.strip()}" not in letter:
        raise LetterTemplateError("The bank complaint letter template is missing its subject line.")
    # The JSON template already begins with the addressee and includes Subject.
    # Keep that exact structure so the preview remains familiar and editable.
    return letter


def _pdf_paragraph_markup(paragraph_text: str) -> str:
    """Escape untrusted text before it reaches ReportLab's paragraph parser."""
    return escape(paragraph_text).replace("\n", "<br/>")


def _validate_letter_text(letter_text: Any) -> str:
    """Validate editable letter text before placing it into a PDF."""
    if not isinstance(letter_text, str) or not letter_text.strip():
        raise LetterInputError("letter_text must be non-empty text.")
    if len(letter_text) > 12000:
        raise LetterInputError("letter_text must be 12000 characters or fewer.")
    if _CREDENTIAL_ASSIGNMENT.search(letter_text):
        raise LetterInputError("The letter text appears to contain an authentication credential.")
    return letter_text


def generate_pdf_from_text(letter_text: str) -> bytes:
    """Render editable letter text to a professionally formatted PDF in memory."""
    safe_text = _validate_letter_text(letter_text)
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except ImportError as exc:
        raise LetterPdfDependencyError(
            "PDF generation requires ReportLab. Install the reportlab package in the application environment."
        ) from exc

    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=22 * mm,
        leftMargin=22 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title="Bank Complaint Letter",
        author="FraudShield",
    )
    base_style = getSampleStyleSheet()["BodyText"]
    body_style = ParagraphStyle(
        "ComplaintBody",
        parent=base_style,
        fontName="Helvetica",
        fontSize=10.5,
        leading=15,
        textColor=colors.HexColor("#202124"),
        alignment=TA_LEFT,
        spaceAfter=5,
    )

    story = []
    for paragraph_text in safe_text.split("\n\n"):
        escaped_paragraph = _pdf_paragraph_markup(paragraph_text)
        story.append(Paragraph(escaped_paragraph or "&#160;", body_style))
        story.append(Spacer(1, 2))
    document.build(story)
    return output.getvalue()


def generate_complaint_pdf(details: Mapping[str, Any]) -> bytes:
    """Generate a PDF from the same letter text returned by the preview API."""
    return generate_pdf_from_text(generate_complaint_letter(details))
