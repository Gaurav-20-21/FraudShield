# FraudShield

Detect the Threat. Stop the Fraud. Take Action.

Team of 3 | Flask + SQLite | 16–25 Dec 2026

## Benchmark Dataset Limitations

The `tests/sample_messages.json` dataset contains **60 synthetic test messages** (30 `scam` / 30 `genuine`) created for rule-based detector testing in FraudShield.

* **Synthetic Data Only:** All messages, phone numbers, OTPs, transaction references, and account details are synthetic and do **not** represent verified real-world fraud incidents or personal records.
* **Expected Classifications:** Labels (`scam` / `genuine`) and `expected_risk` values (`low`, `medium`, `high`) represent intended detector classifications for benchmarking—not legally confirmed fraud determinations. In particular, samples `#27` and `#28` (`suspicious-money-request`) are unverified suspicious patterns grouped under `scam` solely because the benchmark uses binary labels.
* **Real-World Accuracy:** Achieving 100% agreement on this synthetic benchmark does **not** establish real-world detection accuracy, precision, or recall.

## How to run locally
```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
