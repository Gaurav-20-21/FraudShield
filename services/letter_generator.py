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
import unicodedata
from collections.abc import Mapping
from datetime import datetime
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
_CREDENTIAL_LABEL = (
    r"(?:o[\s._-]*t[\s._-]*p|"
    r"(?:(?:u[\s._-]*p[\s._-]*i|a[\s._-]*t[\s._-]*m)[\s._-]*)?"
    r"p[\s._-]*i[\s._-]*n|c[\s._-]*v[\s._-]*v(?:[\s._-]*2)?|"
    r"pass[\s._-]*word|pass[\s._-]*code|security[\s._-]*code|credential|secret)"
)
_EXPLICIT_CREDENTIAL_ASSIGNMENT = re.compile(
    r"(?i)\b" + _CREDENTIAL_LABEL + r"\b\s*[.]?\s*"
    r"(?:(?:is|was|equals?)\b\s*[,;:!?=.-]*|[:=,#-]\s*|[-\u2013\u2014]\s*)"
    r"[\"'`]*([^\s]+)"
)
_NUMERIC_CREDENTIAL_ASSIGNMENT = re.compile(
    r"(?i)\b(?:o[\s._-]*t[\s._-]*p|"
    r"(?:(?:u[\s._-]*p[\s._-]*i|a[\s._-]*t[\s._-]*m)[\s._-]*)?"
    r"p[\s._-]*i[\s._-]*n|c[\s._-]*v[\s._-]*v(?:[\s._-]*2)?)\b[.]?\s+\d+"
)
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d %B %Y",
    "%d %b %Y",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S%z",
    "%d %B %Y, %H:%M IST",
    "%d %b %Y, %H:%M IST",
)
_REQUIRED_PLACEHOLDERS = (
    "{{customer_name}}",
    "{{bank_name}}",
    "{{masked_account}}",
    "{{transaction_date}}",
    "{{amount}}",
    "{{utr_id}}",
    "{{incident_summary}}",
)
_UNRESOLVED_PLACEHOLDER = re.compile(r"{{\s*[^{}]+\s*}}")
_DEVANAGARI_RUN = re.compile(r"[\u0900-\u097F\uA8E0-\uA8FF]+")
_HEBREW_RUN = re.compile(r"[\u0590-\u05FF\uFB1D-\uFB4F]+")
_ACCOUNT_LABEL = re.compile(
    r"(?i)(\b(?:account|acct\.?|a/c)(?:[\s._-]*(?:number|no\.?))?"
    r"\s*(?:is\s*)?[:#-]?\s*)"
    r"((?:\d[\s,./()\-]*){4,}\d)"
)


class LetterInputError(ValueError):
    """Raised when details are missing, invalid, too long, or unsafe."""


class LetterTemplateError(RuntimeError):
    """Raised when the existing complaint-letter JSON template is unusable."""


class LetterPdfDependencyError(RuntimeError):
    """Raised when PDF generation is requested but ReportLab is not installed."""


def _contains_credential_assignment(text: str) -> bool:
    """Detect explicit credential assignments, including one-character values.

    Password/passcode values require an assignment marker or an ``is``/``was``
    connector. PIN, OTP, and CVV labels also accept a bare numeric value because
    that is a common way users describe those credentials. A prose mention
    without a value is not treated as an assignment.
    """
    return bool(
        _EXPLICIT_CREDENTIAL_ASSIGNMENT.search(text)
        or _NUMERIC_CREDENTIAL_ASSIGNMENT.search(text)
    )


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
    cleaned = _remove_nonprinting_controls(cleaned)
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
    return f"\u20b9{format(amount, ',.2f')}"


def _validate_transaction_date(value: Any) -> str:
    """Accept documented date formats and preserve the user's original text.

    Supported formats are ISO date/datetime, DD/MM/YYYY, DD-MM-YYYY,
    DD Month YYYY, DD Mon YYYY, and those written dates with 24-hour time
    followed by IST. A timezone-bearing ISO datetime is also accepted.
    """
    if not isinstance(value, str):
        raise LetterInputError("transaction_date must be text in a supported date format.")
    cleaned = value.strip()
    if not cleaned or len(cleaned) > _MAX_LENGTHS["transaction_date"]:
        raise LetterInputError("transaction_date is required and must use a supported date format.")
    for date_format in _DATE_FORMATS:
        try:
            datetime.strptime(cleaned, date_format)
            return cleaned
        except ValueError:
            continue
    raise LetterInputError("transaction_date must be a valid date in a supported format.")


def _mask_number(digits: str) -> str:
    """Return a masked numeric identifier that keeps only its final four digits."""
    return ("*" * max(4, len(digits) - 4)) + digits[-4:]


def _remove_nonprinting_controls(text: str) -> str:
    """Remove invisible controls while preserving ordinary combining marks."""
    return "".join(
        character
        for character in text
        if character in "\n\r\t"
        or (
            unicodedata.category(character) not in {"Cc", "Cf", "Cs"}
            and ord(character) != 0x034F
        )
    )


def _security_view(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Build an NFKC security view and map each normalized char to source span.

    Combining marks are omitted only from this detection representation. They
    remain in user-visible text unless they are the invisible grapheme joiner.
    This lets security checks recognize labels and digits split by invisible
    characters without stripping accents from names or descriptions.
    """
    normalized: list[str] = []
    source_spans: list[tuple[int, int]] = []
    for index, character in enumerate(text):
        category = unicodedata.category(character)
        if character in "\n\r\t":
            normalized.append(" ")
            source_spans.append((index, index + 1))
            continue
        if category in {"Cc", "Cf", "Cs", "Mn", "Mc", "Me"} or ord(character) == 0x034F:
            continue
        expanded = unicodedata.normalize("NFKC", character)
        for normalized_character in expanded:
            normalized.append(normalized_character)
            source_spans.append((index, index + 1))
    return "".join(normalized), source_spans


def _apply_mapped_replacements(
    text: str,
    normalized_text: str,
    source_spans: list[tuple[int, int]],
    replacements: list[tuple[int, int, str]],
) -> str:
    """Apply normalized match spans to their original source spans in reverse."""
    del normalized_text  # The spans already identify all required source positions.
    mapped = []
    for start, end, replacement in replacements:
        if start < end and end <= len(source_spans):
            mapped.append((source_spans[start][0], source_spans[end - 1][1], replacement))

    # A known account can also match the contextual label expression. Merge
    # overlapping source ranges before editing so stale offsets cannot expose
    # digits or corrupt adjacent text.
    merged: list[tuple[int, int, str]] = []
    for start, end, replacement in sorted(mapped):
        if merged and start < merged[-1][1]:
            old_start, old_end, old_replacement = merged[-1]
            merged[-1] = (old_start, max(old_end, end), old_replacement)
        else:
            merged.append((start, end, replacement))
    for start, end, replacement in reversed(merged):
        text = text[:start] + replacement + text[end:]
    return text


def _redact_account_in_text(text: str, digits: str, masked_account: str) -> str:
    """Redact the known account or a number explicitly labeled as an account."""
    normalized_text, source_spans = _security_view(text)
    replacements: list[tuple[int, int, str]] = []
    normalized_digits, _ = _security_view(digits)
    normalized_digits = re.sub(r"\D", "", normalized_digits)

    if len(normalized_digits) >= 5:
        known_pattern = re.compile(
            r"(?<!\d)" + r"[\s,./()\-]*".join(re.escape(digit) for digit in normalized_digits) + r"(?!\d)"
        )
        replacements.extend(
            (match.start(), match.end(), masked_account)
            for match in known_pattern.finditer(normalized_text)
        )

    for match in _ACCOUNT_LABEL.finditer(normalized_text):
        account_digits = re.sub(r"\D", "", match.group(2))
        replacements.append((match.start(2), match.end(2), _mask_number(account_digits)))

    return _apply_mapped_replacements(text, normalized_text, source_spans, replacements)


def _redact_all_account_numbers(text: str, known_digits: str, masked_account: str) -> str:
    """Redact the known account and contextual account-labeled values only."""
    return _redact_account_in_text(text, known_digits, masked_account)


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
        "transaction_date": _validate_transaction_date(details.get("transaction_date")),
        "amount": _validate_amount(details.get("amount")),
        "utr_id": _clean_text(details, "utr_id"),
        "incident_summary": _clean_text(details, "incident_summary"),
        "contact_details": _clean_text(details, "contact_details", required=False),
    }
    raw_account = _clean_text(details, "masked_account")
    account_digits = re.sub(r"\D", "", raw_account)
    normalized["masked_account"] = _mask_account_number(raw_account)

    for field, text in normalized.items():
        security_text, _ = _security_view(text)
        if _contains_credential_assignment(security_text):
            if field == "contact_details":
                raise LetterInputError("Contact details must not contain authentication credentials.")
            if field == "incident_summary":
                raise LetterInputError("Incident description must not contain authentication credentials.")
            raise LetterInputError(f"{field} must not contain authentication credentials.")
        if field not in {"amount", "transaction_date"}:
            normalized[field] = _redact_all_account_numbers(
                text,
                "" if field == "utr_id" else account_digits,
                normalized["masked_account"],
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
    declared_placeholders = letter_data.get("placeholders")
    if not isinstance(declared_placeholders, list) or any(
        not isinstance(item, str) for item in declared_placeholders
    ):
        raise LetterTemplateError("The bank complaint letter template has an invalid placeholder list.")
    if any(
        placeholder not in declared_placeholders or placeholder not in template
        for placeholder in _REQUIRED_PLACEHOLDERS
    ):
        raise LetterTemplateError("The bank complaint letter template is missing a required placeholder.")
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

    if _UNRESOLVED_PLACEHOLDER.search(letter):
        raise LetterTemplateError("The generated bank complaint letter contains unresolved placeholders.")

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
    """Escape text and select bundled fonts for Hebrew and Devanagari runs."""
    pieces: list[str] = []
    position = 0
    script_runs = sorted(
        [*_DEVANAGARI_RUN.finditer(paragraph_text), *_HEBREW_RUN.finditer(paragraph_text)],
        key=lambda match: match.start(),
    )
    for match in script_runs:
        pieces.append(escape(paragraph_text[position : match.start()]))
        font_name = "FraudShieldDevanagari" if _DEVANAGARI_RUN.fullmatch(match.group(0)) else "FraudShieldHebrew"
        pieces.append(
            f'<font name="{font_name}">'
            + escape(match.group(0))
            + "</font>"
        )
        position = match.end()
    pieces.append(escape(paragraph_text[position:]))
    # Vera (the Latin font) has no Indian rupee glyph. The bundled
    # Devanagari font includes it, so route this one symbol explicitly without
    # changing the surrounding script runs or their shaping behavior.
    return "".join(pieces).replace("₹", '<font name="FraudShieldCurrency">₹</font>').replace("\n", "<br/>")


def _split_pdf_script_runs(paragraph_text: str) -> list[tuple[str, str]]:
    """Keep RTL and complex-script runs independently shaped.

    ReportLab's experimental bidi/shaping path can corrupt glyph subsets when
    Devanagari, Hebrew, and punctuation are shaped together. Splitting script
    runs preserves their source order and gives each run the correct direction
    and embedded font. Paragraph construction lays these runs out inline.
    """
    matches = sorted(
        [*_DEVANAGARI_RUN.finditer(paragraph_text), *_HEBREW_RUN.finditer(paragraph_text)],
        key=lambda match: match.start(),
    )
    if not matches:
        return [(paragraph_text, "latin")]

    runs: list[tuple[str, str]] = []
    position = 0
    for match in matches:
        if position < match.start():
            runs.append((paragraph_text[position : match.start()], "latin"))
        run_type = "devanagari" if _DEVANAGARI_RUN.fullmatch(match.group(0)) else "hebrew"
        runs.append((match.group(0), run_type))
        position = match.end()
    if position < len(paragraph_text):
        runs.append((paragraph_text[position:], "latin"))
    return runs


def _pdf_run_width(paragraph: Any) -> float:
    """Return the natural single-line width of an independently shaped run."""
    paragraph.wrap(10000, 10000)
    lines = getattr(paragraph.blPara, "lines", ())
    if not lines:
        return 1
    return max(1, max(line.maxWidth - line.extraSpace for line in lines) + 0.5)


def _pdf_run_groups(runs: list[tuple[str, str]]) -> list[list[tuple[str, str]]]:
    """Keep labels with the following script run and punctuation with text."""
    groups: list[list[tuple[str, str]]] = []
    position = 0
    while position < len(runs):
        text, script = runs[position]
        if script == "latin" and position + 1 < len(runs):
            next_text, next_script = runs[position + 1]
            label = text.rstrip().endswith(":")
            punctuation_only = bool(text.strip()) and all(
                not character.isalnum() and not character.isspace()
                for character in text.strip()
            )
            if next_script != "latin" and (label or punctuation_only):
                groups.append([(text, script), (next_text, next_script)])
                position += 2
                continue
        groups.append([runs[position]])
        position += 1
    return groups


def _register_pdf_fonts() -> None:
    """Register bundled, embedded Unicode fonts and require HarfBuzz shaping."""
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont, uharfbuzz
    except ImportError as exc:
        raise LetterPdfDependencyError(
            "Unicode PDF generation requires ReportLab and its HarfBuzz support."
        ) from exc

    if uharfbuzz is None:
        raise LetterPdfDependencyError(
            "Unicode PDF generation requires the pinned uharfbuzz dependency."
        )

    font_dir = Path(__file__).resolve().parent.parent / "assets" / "fonts"
    import reportlab

    font_files = {
        "FraudShieldLatin": Path(reportlab.__file__).resolve().parent / "fonts" / "Vera.ttf",
        "FraudShieldHebrew": font_dir / "NotoSansHebrew-Regular.ttf",
        "FraudShieldDevanagari": font_dir / "NotoSansDevanagari-Regular.ttf",
    }
    for font_name, font_path in font_files.items():
        if font_name not in pdfmetrics.getRegisteredFontNames():
            if not font_path.is_file():
                raise LetterPdfDependencyError(
                    f"A bundled Unicode PDF font is missing: {font_path.name}."
                )
            try:
                pdfmetrics.registerFont(TTFont(font_name, str(font_path), shapable=True))
            except (OSError, ValueError) as exc:
                raise LetterPdfDependencyError(
                    f"A bundled Unicode PDF font could not be loaded: {font_path.name}."
                ) from exc

    # ReportLab's HarfBuzz subset path cannot subset the rupee glyph from this
    # font reliably. Register a non-shaped alias for this standalone symbol;
    # the Devanagari run font above remains shaped as before.
    currency_font = "FraudShieldCurrency"
    currency_path = font_dir / "NotoSansDevanagari-Regular.ttf"
    if currency_font not in pdfmetrics.getRegisteredFontNames():
        try:
            pdfmetrics.registerFont(TTFont(currency_font, str(currency_path), shapable=False))
        except (OSError, ValueError) as exc:
            raise LetterPdfDependencyError(
                f"A bundled Unicode PDF font could not be loaded: {currency_path.name}."
            ) from exc


def _validate_letter_text(letter_text: Any) -> str:
    """Validate editable letter text before placing it into a PDF."""
    if not isinstance(letter_text, str) or not letter_text.strip():
        raise LetterInputError("letter_text must be non-empty text.")
    if len(letter_text) > 12000:
        raise LetterInputError("letter_text must be 12000 characters or fewer.")
    safe_text = _remove_nonprinting_controls(letter_text)
    security_text, _ = _security_view(safe_text)
    if _contains_credential_assignment(security_text):
        raise LetterInputError("The letter text appears to contain an authentication credential.")
    return _redact_all_account_numbers(safe_text, "", "****")


def generate_pdf_from_text(letter_text: str) -> bytes:
    """Render editable letter text to a professionally formatted PDF in memory."""
    safe_text = _validate_letter_text(letter_text)
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise LetterPdfDependencyError(
            "PDF generation requires ReportLab. Install the reportlab package in the application environment."
        ) from exc

    _register_pdf_fonts()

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
        fontName="FraudShieldLatin",
        fontSize=10.5,
        leading=15,
        textColor=colors.HexColor("#202124"),
        alignment=TA_LEFT,
        spaceAfter=5,
        shaping=1,
    )
    currency_style = ParagraphStyle(
        "ComplaintBodyCurrency",
        parent=body_style,
        shaping=0,
    )
    rtl_style = ParagraphStyle(
        "ComplaintBodyRTL",
        parent=body_style,
        alignment=2,
        wordWrap="RTL",
    )
    devanagari_style = ParagraphStyle(
        "ComplaintBodyDevanagari",
        parent=body_style,
        fontName="FraudShieldDevanagari",
        wordWrap="LTR",
    )

    story = []
    for paragraph_text in safe_text.split("\n\n"):
        runs = _split_pdf_script_runs(paragraph_text)
        if len(runs) == 1:
            script_text, script = runs[0]
            paragraph_style = (
                rtl_style if script == "hebrew"
                else devanagari_style if script == "devanagari"
                else currency_style if "₹" in script_text
                else body_style
            )
            story.append(Paragraph(_pdf_paragraph_markup(script_text) or "&#160;", paragraph_style))
            story.append(Spacer(1, 2))
            continue

        # Keep each script in its own Paragraph so ReportLab shapes and
        # subsets each font independently. Borderless table rows place those
        # paragraphs inline, keeping labels and punctuation next to their
        # corresponding script instead of giving every run a separate line.
        available_width = document.width
        row_cells: list[Any] = []
        row_widths: list[float] = []
        row_width = 0.0

        def flush_run_row() -> None:
            nonlocal row_cells, row_widths, row_width
            if row_cells:
                story.append(
                    Table(
                        [row_cells],
                        colWidths=row_widths,
                        hAlign="LEFT",
                        style=TableStyle(
                            [
                                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                                ("TOPPADDING", (0, 0), (-1, -1), 0),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ]
                        ),
                    )
                )
                row_cells = []
                row_widths = []
                row_width = 0.0

        for group in _pdf_run_groups(runs):
            group_cells: list[Any] = []
            group_widths: list[float] = []
            for script_text, script in group:
                if script == "hebrew":
                    paragraph_style = rtl_style
                elif script == "devanagari":
                    paragraph_style = devanagari_style
                elif "₹" in script_text:
                    # Use the font's direct cmap for the standalone currency
                    # glyph; shaping it in ReportLab 5.2 produces an invalid
                    # subset glyph ID.
                    paragraph_style = currency_style
                else:
                    paragraph_style = body_style
                run_paragraph = Paragraph(
                    _pdf_paragraph_markup(script_text) or "&#160;",
                    paragraph_style,
                )
                group_cells.append(run_paragraph)
                group_widths.append(_pdf_run_width(run_paragraph) + 2)

            group_width = sum(group_widths)
            if group_width > available_width:
                width_scale = available_width / group_width
                group_widths = [width * width_scale for width in group_widths]
                group_width = available_width
            if row_cells and row_width + group_width > available_width:
                flush_run_row()
            row_cells.extend(group_cells)
            row_widths.extend(group_widths)
            row_width += group_width

        flush_run_row()
        story.append(Spacer(1, 2))
    document.build(story)
    return output.getvalue()


def generate_complaint_pdf(details: Mapping[str, Any]) -> bytes:
    """Generate a PDF from the same letter text returned by the preview API."""
    return generate_pdf_from_text(generate_complaint_letter(details))
