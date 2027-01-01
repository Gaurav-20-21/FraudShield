
from datetime import date, datetime, time
from io import BytesIO

from flask import Flask, render_template, jsonify, request, send_file

from services.url_checker import analyze_url
from services.message_checker import analyze_message
from services.database import initialize_database, seed_blocklists
from services.emergency_response import EmergencyResponseDataError, generate_emergency_response
from services.letter_generator import (
    LetterInputError,
    LetterPdfDependencyError,
    LetterTemplateError,
    generate_complaint_letter,
    generate_pdf_from_text,
)


app = Flask(__name__)


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "connect-src 'self'; "
        "img-src 'self'; "
        "font-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )
    return response

# Limit incoming request bodies to 64 KB.
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

# Initialize the database and blocklists.
initialize_database()
seed_blocklists()


def get_json_data():
    if not request.is_json:
        return None, (
            jsonify({
                "error": "Content-Type must be application/json."
            }),
            415
        )

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return None, (
            jsonify({
                "error": "Invalid JSON request body."
            }),
            400
        )

    return data, None


def get_api_json_data():
    """Read an API JSON object and return errors in the Golden Hour format."""
    if not request.is_json:
        return None, (jsonify({"success": False, "error": "Content-Type must be application/json."}), 415)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, (jsonify({"success": False, "error": "Invalid JSON request body."}), 400)
    return data, None


def api_error(message, status):
    return jsonify({"success": False, "error": message}), status


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/check-url", methods=["POST"])
def check_url():
    data, error_response = get_json_data()

    if error_response:
        return error_response

    url = data.get("url", "")

    try:
        result = analyze_url(url)
        return jsonify(result)

    except ValueError as error:
        return jsonify({
            "error": str(error)
        }), 400


@app.route("/api/check-message", methods=["POST"])
def check_message():
    data, error_response = get_json_data()

    if error_response:
        return error_response

    message = data.get("message", "")

    try:
        result = analyze_message(message)
        return jsonify(result)

    except ValueError as error:
        return jsonify({
            "error": str(error)
        }), 400


@app.route("/api/emergency-response", methods=["POST"])
def emergency_response():
    data, error_response = get_api_json_data()
    if error_response:
        return error_response

    required = ("fraud_type", "payment_mode", "transaction_date", "transaction_time")
    missing = [field for field in required if field not in data or data[field] is None or data[field] == ""]
    if missing:
        return api_error("Missing required fields: " + ", ".join(missing) + ".", 400)

    try:
        date_text = data["transaction_date"]
        time_text = data["transaction_time"]
        if not isinstance(date_text, str) or date.fromisoformat(date_text).isoformat() != date_text:
            raise ValueError
        if not isinstance(time_text, str):
            raise ValueError
        parsed_time = time.fromisoformat(time_text)
        canonical_time = parsed_time.isoformat(timespec="minutes" if len(time_text) == 5 else "auto")
        if parsed_time.tzinfo is not None or canonical_time != time_text:
            raise ValueError
        transaction_datetime = datetime.combine(date.fromisoformat(date_text), parsed_time)
    except (TypeError, ValueError):
        return api_error("transaction_date must be YYYY-MM-DD and transaction_time must be a valid local time.", 400)

    try:
        result = generate_emergency_response(
            fraud_type=data["fraud_type"],
            payment_method=data["payment_mode"],
            transaction_datetime=transaction_datetime,
            bank_category=data.get("bank_category"),
        )
        if not result.get("valid"):
            return api_error(" ".join(result.get("validation", {}).get("errors", [])) or "Invalid request.", 400)
        incident = result.get("incident", {})
        if not incident.get("fraud_type") or not incident.get("payment_method"):
            return api_error("fraud_type and payment_mode must be supported values.", 400)
        rbi_guidance = result.get("rbi_guidance", {})
        return jsonify({
            "success": True,
            "data": {
                "actions": result["steps"],
                "reporting_guidance": {
                    "helpline": "1930",
                    "portal": "https://cybercrime.gov.in/",
                    "rbi_guidance": rbi_guidance,
                    "warning": result["warning"],
                },
                "reporting_deadlines": {
                    "immediate_reporting": "Report to your bank and call 1930 immediately.",
                    "applicable_conditions": rbi_guidance.get("conditions", []),
                },
                "evidence_checklist": result["evidence_checklist"],
            },
        })
    except (EmergencyResponseDataError, KeyError, TypeError, ValueError):
        app.logger.error("Emergency response service failed.")
        return api_error("Emergency response guidance is temporarily unavailable.", 500)
    except Exception:
        app.logger.error("Unexpected emergency response failure.")
        return api_error("Emergency response guidance is temporarily unavailable.", 500)


@app.route("/api/generate-letter", methods=["POST"])
def generate_letter():
    data, error_response = get_api_json_data()
    if error_response:
        return error_response
    details = data.get("details")
    if not isinstance(details, dict) or not details:
        return api_error("details must be a non-empty object.", 400)
    try:
        letter_text = generate_complaint_letter(details)
        return jsonify({"success": True, "data": {"letter_text": letter_text}})
    except LetterInputError as error:
        return api_error(str(error), 400)
    except LetterTemplateError:
        app.logger.error("Complaint letter template failed.")
        return api_error("Complaint letter generation is temporarily unavailable.", 500)
    except Exception:
        app.logger.error("Unexpected complaint letter generation failure.")
        return api_error("Complaint letter generation is temporarily unavailable.", 500)


@app.route("/api/download-letter", methods=["POST"])
def download_letter():
    data, error_response = get_api_json_data()
    if error_response:
        return error_response
    letter_text = data.get("letter_text")
    if not isinstance(letter_text, str) or not letter_text.strip():
        return api_error("letter_text must be non-empty text.", 400)
    try:
        pdf_bytes = generate_pdf_from_text(letter_text)
        if not isinstance(pdf_bytes, bytes) or not pdf_bytes.startswith(b"%PDF"):
            app.logger.error("PDF service returned an invalid document")
            return api_error("PDF generation failed.", 500)
        return send_file(
            BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name="fraud-complaint-letter.pdf",
        )
    except LetterInputError as error:
        return api_error(str(error), 400)
    except LetterPdfDependencyError:
        app.logger.error("PDF dependency failed.")
        return api_error("PDF generation is temporarily unavailable.", 500)
    except Exception:
        app.logger.error("Unexpected PDF generation failure.")
        return api_error("PDF generation failed.", 500)


@app.errorhandler(413)
def request_too_large(error):
    message = "Request body is too large. Maximum size is 64 KB."
    if request.path in {
        "/api/emergency-response",
        "/api/generate-letter",
        "/api/download-letter",
    }:
        return api_error(message, 413)
    return jsonify({"error": message}), 413


if __name__ == "__main__":
    app.run(debug=False)
