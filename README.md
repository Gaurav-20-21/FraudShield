# FraudShield

**Detect the Threat. Stop the Fraud. Take Action.**

FraudShield is a cybercrime detection and emergency-response web application built for India. It analyzes suspicious messages and URLs using an explainable rule-based engine, provides step-by-step **Golden Hour** guidance for victims, and organizes evidence for official reporting through **1930** and [cybercrime.gov.in](https://cybercrime.gov.in/).

## Setup & Running Locally

Use Python 3.10 or newer. Gunicorn is intended for Linux/Unix; on Windows,
use Flask's development server for local work.

### Windows (PowerShell)

```powershell
git clone https://github.com/Gaurav-20-21/FraudShield.git
cd FraudShield
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

The development server is available at `http://127.0.0.1:5000`.

### Linux / macOS

```bash
git clone https://github.com/Gaurav-20-21/FraudShield.git
cd FraudShield
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python3 app.py
```

For a local Gunicorn run on Linux/macOS:

```bash
gunicorn --bind 127.0.0.1:8000 app:app
```

The WSGI entry point is `app:app`. `gunicorn==27.0.1` requires Python 3.10 or
newer. Gunicorn does not run natively on Windows.

## Testing

Run the complete Python test suite from the repository root:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

The frontend URL normalization test uses Node's built-in test runner and has no
additional package dependencies:

```bash
node --test tests/frontend_url_norm.test.js
```

To smoke-test the URL and message APIs while the local server is running:

```bash
curl -sS -X POST http://127.0.0.1:5000/api/check-url \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.com"}'

curl -sS -X POST http://127.0.0.1:5000/api/check-message \
  -H "Content-Type: application/json" \
  -d '{"message":"Please review this test message."}'
```

On Linux, validate Gunicorn configuration and startup with:

```bash
gunicorn --check-config app:app
gunicorn --bind 127.0.0.1:8000 app:app
```

Then send the API smoke-test requests to port `8000`. This Linux-only check can
also run in a Linux CI job or an isolated Linux container.

## Render Staging Deployment

Create a separate Render **Web Service** for staging and select the approved
staging branch. Do not point the production service at this branch.

- **Build command:** `python -m pip install -r requirements.txt`
- **Start command:** `gunicorn --bind 0.0.0.0:$PORT app:app`
- **Health check path:** `/` (the application has no dedicated `/healthz` route)

Render supplies `PORT`; the application currently reads no other
application-specific environment variables and requires no API keys or
secrets. Verify that the selected Render Python version is 3.10 or newer and
that all pinned dependencies install successfully.

### SQLite storage

The database path is `data/fraudshield.db`, relative to the application root.
Without a persistent disk, changes in the SQLite database can be lost when
Render replaces or restarts the instance. Startup recreates the tables and
loads the checked-in blocklist, but runtime-added database entries are not
recovered.

For staging persistence, attach a Render persistent disk mounted at the
application root's `data` directory—the directory that resolves to
`BASE_DIR / "data"` in `services/database.py`. Confirm the actual application
root in Render before setting the mount path; mounting elsewhere will not
persist this database without a code change. SQLite on a local disk is intended
for a single service instance, not multiple independently scaled instances.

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
- **SIM-swapping behavior:** The `sim_swapping_account_compromise` selection still maps to the generic account-takeover backend guidance; it is not SIM-swap-specific. The `sim_swapping_only` selection uses frontend telecom guidance and does not request a backend emergency plan. This behavior is documented as-is and has not been changed.
- **Emergency guidance:** Golden Hour and RBI content is informational, may depend on the selected category and transaction date, and is not a guarantee of recovery, refund, or compensation. Confirm current requirements through the bank and official authorities.
