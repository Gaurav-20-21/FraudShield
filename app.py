
from flask import Flask, render_template, jsonify, request

from services.url_checker import analyze_url
from services.message_checker import analyze_message
from services.database import initialize_database, seed_blocklists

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


@app.errorhandler(413)
def request_too_large(error):
    return jsonify({
        "error": "Request body is too large. Maximum size is 64 KB."
    }), 413


if __name__ == "__main__":
    app.run(debug=False)
