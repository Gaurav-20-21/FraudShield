from flask import Flask, render_template, jsonify, request
from flask_cors import CORS
from services.url_checker import analyze_url
from services.message_checker import analyze_message
from services.database import initialize_database, seed_blocklists

app = Flask(__name__)
# Create required SQLite tables when the application starts.
initialize_database()
seed_blocklists()
CORS(app)  # so frontend can call your APIs

def get_json_data():
    if not request.is_json:
        return None, (jsonify({
            "error": "Content-Type must be application/json."
        }), 415)

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return None, (jsonify({
            "error": "Invalid JSON request body."
        }), 400)

    return data, None

@app.route('/')
def home():
    return render_template('index.html')  # B will make this later

@app.route('/api/check-url', methods=['POST'])
def check_url():
    data, error_response = get_json_data()

    if error_response:
        return error_response

    url = data.get('url', '')

    try:
        result = analyze_url(url)
        return jsonify(result)

    except ValueError as error:
        return jsonify({
            "error": str(error)
        }), 400

@app.route('/api/check-message', methods=['POST'])
def check_message():
    data, error_response = get_json_data()

    if error_response:
        return error_response

    message = data.get('message', '')

    try:
        result = analyze_message(message)
        return jsonify(result)

    except ValueError as error:
        return jsonify({
            "error": str(error)
        }), 400

if __name__ == '__main__':
    app.run(debug=True)