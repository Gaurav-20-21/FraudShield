# Round 3 Project Report

## Project Overview

FraudShield is an explainable, rule-based cyber-fraud assistance application for India. The verified implementation combines URL and message risk checks with local Flask API routes for RBI-aware emergency guidance, evidence checklist data, complaint-letter generation, and in-memory PDF generation.

**Team:** Cyber Ka Chacha
**College:** AISSMS IOIT, Pune
**Hackathon:** OpenVerse '26

## Audited Revision and Frontend Status

The audit is scoped to commit `f9207c9f4b24eb34713368931399f21bd4574a1e` (`Add Golden Hour API security regression tests`, committed 27 December 2026). The worktree source and test files were not changed.

Pull request #14, `feat/golden-hour-integration`, is open and not merged. Its frontend integration remains PENDING and must not be described as completed functionality for this audited revision.

## 1. Problem Statement

Victims of cyber fraud often lose critical time deciding whom to call, what evidence to save, and how to report an unauthorized transaction. A second problem is presenting liability or compensation as guaranteed. The application therefore aims to turn immediate reporting, evidence preservation, and bank/cybercrime escalation into a structured workflow while keeping its uncertainty explicit.

## 2. Existing Solutions and Limitations

Typical SMS/URL filters and generic cybercrime pages do not provide a connected incident workflow. ScamLens-style heuristic checks can identify suspicious patterns but cannot prove fraud. 1930 and cybercrime.gov.in provide official reporting channels, but users still need to preserve evidence and contact the bank. Bank complaint processes also vary by institution and incident facts.

## 3. Proposed FraudShield Solution

The verified solution includes:

- URL and suspicious-message risk scoring.
- A 12-category local fraud-awareness data library.
- Five Golden Hour steps loaded from JSON.
- A 10-point evidence checklist.
- A date/category-aware RBI guidance service.
- Editable complaint-letter text and in-memory PDF output.
- Account masking and credential rejection.

## 4. Golden Hour Functionality

Locally implemented and tested APIs return a five-step emergency plan, 1930 and cybercrime.gov.in reporting guidance, applicable RBI guidance, and the evidence checklist.

Not implemented in this repository: a Golden Hour frontend, interactive fraud-category form, progress tracker, checklist state persistence, letter editor UI, or PDF Blob download.

The live Render deployment's Golden Hour POST availability is not established by this audit: only live GET probes were made, and POST-only routes can validly return 404 to GET. The live homepage and original ScamLens frontend were observed separately.

## 5. Technical Architecture

The application is a Flask server with Jinja templates and static JavaScript. Flask routes call Python service modules:

- `app.py` — HTTP routes and response contracts.
- `services/emergency_response.py` — input normalization, RBI/date guidance, emergency steps.
- `services/letter_generator.py` — validation, masking, letter template, PDF rendering.
- `services/database.py` — original database/blocklist setup.
- `services/message_checker.py` and `services/url_checker.py` — original ScamLens heuristics.
- `data/*.json` — awareness, emergency, and checklist data.

## 6. Technology Stack

- Python 3
- Flask
- Jinja2
- ReportLab, uharfbuzz, and pypdf
- Vanilla HTML/CSS/JavaScript
- SQLite support in repository services
- unittest test framework

## 7. Implementation Details

### ScamLens APIs

The original `/api/check-url` and `/api/check-message` APIs remain implemented and pass existing regression tests.

### Emergency API

`POST /api/emergency-response` accepts `fraud_type`, `payment_mode`, `transaction_date`, `transaction_time`, and optional `bank_category`. It validates date/time and normalizes only documented aliases. Unknown categories are rejected or receive generic handling by the implementation. Original frontend IDs are not necessarily direct backend values and require explicit adapters and tests.

### Evidence data

The 10-point evidence checklist is loaded with the emergency data and returned by the backend.

### Complaint workflow

`POST /api/generate-letter` validates seven required details and optional contact details. `POST /api/download-letter` validates editable text and returns a PDF.

## 8. Security and Privacy Considerations

- No OTP, PIN, CVV, password, or credential fields are accepted in the emergency or letter workflows.
- Credential-like text is rejected from letter details and direct PDF text.
- Account numbers are masked in the letter and redactable account values in incident text.
- PDFs are generated in memory, not written to disk.
- API request bodies are capped at 64 KB.
- Service exceptions return generic responses without private exception text.
- The URL and message APIs analyze submitted text; the URL checker does not fetch the submitted website.

## 9. Testing Methodology

The audit used:

- Exact Windows test invocation: `& '.\venv\Scripts\python.exe' -m unittest discover -s tests -v`
- Discovery scope: the `tests/` directory on commit `f9207c9f4b24eb34713368931399f21bd4574a1e` and its worktree.
- ScamLens 60-case synthetic benchmark.
- Direct Flask test-client probes for category IDs and API behavior.
- Live HTTP probes for the deployed homepage and Golden Hour routes.
- Source inspection for frontend and data integration.
- PDF signature, MIME, page, masking, and in-memory persistence tests.
- Static source search for `localStorage`, response trackers, checklist rendering, and PDF Blob logic.

## 10. Actual Testing Results

- Existing suite: **122 tests, 122 passed, 0 failed, 0 errors**.
- Reconciliation required: the previously reported 138-test result is not comparable until the prior command, discovery scope, revision/branch, and test files are identified and rerun. It is not combined with the current 122-test result.
- Synthetic message benchmark: **60 passed, 0 failed**.
- Local emergency, letter, PDF, and existing ScamLens API tests: passed.
- Live deployment: homepage GET passed. Live GET probes for all three Golden Hour routes returned 404; live POST availability remains UNVERIFIED.
- All 12 original category IDs: direct API probe returned 400.
- Evidence checklist backend: 10 items loaded; frontend unavailable.
- Response tracker: unavailable.
- Loan App Fraud: unresolved.
- Complaint workflow: local backend PASS; frontend PENDING/NOT AVAILABLE.

## 11. Known Limitations

- The live deployment revision of Person C functionality is not established by live GET evidence; separate live POST and browser tests are required.
- No verified category-to-backend adapter currently maps the 12 original frontend IDs.
- The backend does not model SIM swapping distinctly.
- The loan-app category has no suitable implementation.
- There is no response tracker or checklist persistence.
- There is no frontend PDF editor/download path.
- RBI 2026 direction numbers, compensation figures, and associated deadlines remain UNVERIFIED until official RBI source documents are inspected.
- The 1930 official URL is not included.
- The benchmark is synthetic and is not a real-world accuracy claim.

## 12. Future Improvements

1. Add a one-to-many category adapter and explicit alias tests for all 12 categories.
2. Add SIM compromise and loan-app/unlawful-lending incident subtypes.
3. Distinguish UPI, card, wallet, bank-transfer, and QR-payment-request modes.
4. Build and integrate the checklist and response tracker in the frontend.
5. Add an editable letter preview and Blob download in the frontend.
6. Add official RBI PDF/effective-date links and an official 1930 source link.
7. Add response acknowledgement timestamps and privacy-safe persistence options.
8. Add targeted Digital Arrest and Online Shopping tests.
9. Redeploy the repository revision containing the tested backend features.

## 13. Conclusion

FraudShield has a verified ScamLens core and substantial local backend infrastructure for the Golden Hour in the audited revision. It is not ready as a complete 12-category end-to-end demo. Live POST availability, live frontend integration, checklist rendering, response tracking, and the editable letter/PDF UI remain unverified or pending. Submission can proceed if it explicitly demos only verified local backend features and the remaining integration work is disclosed; it must not claim PR #14 or pending frontend work as merged completed functionality.
