from flask import Flask, render_template, jsonify, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)  # so frontend can call your APIs

@app.route('/')
def home():
    return render_template('index.html')  # B will make this later

@app.route('/api/check-url', methods=['POST'])
def check_url():
    data = request.get_json()
    url = data.get('url', '')
    
    # Temporary dummy response (you will replace this tomorrow)
    return jsonify({
        "score": 75,
        "level": "High",
        "reasons": ["Temporary test reason – replace with real rules"],
        "next_steps": ["Do not click the link", "Report it"]
    })

@app.route('/api/check-message', methods=['POST'])
def check_message():
    data = request.get_json()
    message = data.get('message', '')
    
    return jsonify({
        "score": 80,
        "level": "High",
        "reasons": ["Temporary test reason"],
        "next_steps": ["Do not share OTP", "Call 1930"]
    })

if __name__ == '__main__':
    app.run(debug=True)