# FraudShield

**Detect the Threat. Stop the Fraud. Take Action.**

FraudShield is a cybercrime detection and emergency-response web application built for India. It analyzes suspicious messages and URLs using an explainable rule-based engine, provides step-by-step **Golden Hour** guidance for victims, and organizes evidence for official reporting through **1930** and cybercrime.gov.in https://cybercrime.gov.in/.

## Setup & Running Locally

### Windows (PowerShell)

```powershell
git clone https://github.com/Gaurav-20-21/FraudShield.git https://github.com/Gaurav-20-21/FraudShield.git
cd FraudShield
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

### Linux / macOS

```bash
git clone https://github.com/Gaurav-20-21/FraudShield.git https://github.com/Gaurav-20-21/FraudShield.git
cd FraudShield
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 app.py
```

## Running the Benchmark

```bash
python -m tests.benchmark_messages
```

## Benchmark Dataset & Results

The `tests/sample_messages.json` dataset contains **60 synthetic test messages** (30 `scam` / 30 `genuine`) created for rule-based detector testing in FraudShield.

- **Benchmark Results:** 60 passed, 0 failed (**100% synthetic agreement**).

### Limitations & Disclaimer

- **Synthetic Data Only:** All messages, phone numbers, OTPs, transaction references, and account details are synthetic and do **not** represent verified real-world fraud incidents or personal records.
- **Expected Classifications:** Labels (`scam` / `genuine`) and `expected_risk` values (`low`, `medium`, `high`) represent intended detector classifications for benchmarking—not legally confirmed fraud determinations. In particular, samples `#27` and `#28` (`suspicious-money-request`) are unverified suspicious patterns grouped under `scam` solely because the benchmark uses binary labels.
- **Real-World Accuracy:** Achieving 100% agreement on this synthetic benchmark does **not** represent real-world fraud detection accuracy, precision, or recall.