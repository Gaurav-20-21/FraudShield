# FraudShield Golden Hour Final Audit

**Project:** FraudShield
**Hackathon:** OpenVerse '26
**Team:** Cyber Ka Chacha
**College:** AISSMS IOIT, Pune
**Audit date:** 31 December 2026

## Status Key

- **PASS** — Implementation and relevant tests are both present and passing.
- **FAIL** — Verified implementation or integration is incorrect or missing.
- **PENDING** — Partially implemented or limited testing; no demonstrated end-to-end result.
- **UNRESOLVED** — The project does not provide suitable verified implementation.
- **UNVERIFIED** — Information or functionality requires independent evidence that was not available in this audit.

## Audit Scope and Revision

This report audits local repository state at commit `f9207c9f4b24eb34713368931399f21bd4574a1e` (`Add Golden Hour API security regression tests`, committed 27 December 2026), in the worktree where the existing source files remained unchanged and this documentation was added.

Pull request #14, `feat/golden-hour-integration`, was open and not merged at audit time. Its head is `2558fd07e1177e515fd62d459fd97e9993faf97a`; it was not the audited main-working-tree revision and its frontend or integration changes must not be presented as merged functionality.

## Executive Summary

The repository has a healthy local Flask backend and 122 passing existing unit/API tests. The live Render deployment serves the homepage and original ScamLens APIs, but this audit did not issue live POST requests to the three Golden Hour routes. A live GET 404 for POST-only routes is not evidence that the POST endpoints themselves are unavailable.

The audited revision does not contain an implemented and verified Golden Hour frontend or response tracker. The evidence checklist exists in backend data/API responses, but it has no verified frontend rendering or persistence implementation in this audited revision. Complaint letter preview and PDF generation are implemented and locally tested. The fraud-category data contains all 12 named categories. Original frontend IDs are not direct aliases of all normalized backend values; Gaurav's proposed mappings remain hypotheses until explicit mapping tests are run.

## 1. Twelve-Fraud-Category Audit

The original frontend-style IDs below are from `data/fraud_types.json`. Backend values are only those explicitly normalized in `services/emergency_response.py`. A direct test of every original data ID returned HTTP 400 for all 12 through `/api/emergency-response`. This result proves that an unadapted original ID is unsupported, but it does **not** invalidate Gaurav's proposed mappings. The proposed mappings below have not all been exercised, and category routing itself has not been implemented or tested in the audited revision.

| # | Original frontend category ID | Proposed backend fraud type | Backend normalization | Guidance assessment | Response testing | Missing/incorrect guidance | Status |
|---|---|---|---|---|---|---|---|
| 1 | `upi-payment-fraud` | `upi_fraud` | Original ID is unsupported until adapted; `upi fraud` and `upi` are directly normalized backend values | UPI category data warns against PIN entry and collect requests; proposed security guidance can secure UPI access | Alias/payment tests exist; the original ID-to-`upi_fraud` route is untested | The mapping is plausible but requires an adapter test; do not infer it from the ID-only 400 | **PENDING** |
| 2 | `fake-customer-care-fraud` | `impersonation` or `remote_access` by scenario | Original ID is unsupported until adapted; each proposed normalized backend value exists | Data is appropriate: official numbers, no remote access, no OTP/PIN/CVV/password | Generic impersonation/remote-access behavior exists; no customer-care category test | Scenario-specific mapping and test are missing | **PENDING** |
| 3 | `phishing-website-fraud` | `phishing` | Original ID is unsupported until adapted; `phishing` and `phishing scam` are normalized aliases | Semantically appropriate: close the link, secure credentials, bank/report | `phishing` is tested; original ID and adapter are not | Add a mapping test rather than changing the proposed mapping | **PENDING** |
| 4 | `otp-account-takeover` | `account_takeover` | Original ID is unsupported until adapted; `account takeover` is a normalized backend value | Appropriate if an account is compromised, including password/session/2FA guidance | Account-takeover backend behavior is tested; original category/adaptation is not | OTP-only attempts should not be conflated with completed takeover without an explicit scenario model | **PENDING** |
| 5 | `fake-job-fraud` | `social_engineering` (proposed) | Original ID and proposed adapter are untested; `social engineering` is normalized | Job data is appropriate, but emergency service has no job-specific extra step | No fake-job-specific response test | The mapping is plausible but not demonstrated | **PENDING** |
| 6 | `investment-trading-scam` | `unauthorized_transaction` or `impersonation` depending on fact pattern (proposed) | Original ID and proposed scenario mapping are untested | Category data is appropriate, including stopping additional deposits and preserving records | No investment/trading-specific response test | Generic wording may omit SEBI reporting; mapping requires an incident subtype/test | **PENDING** |
| 7 | `digital-arrest-scam` | `impersonation` (proposed) | Original ID and adapter are untested; `impersonation` exists | Data says to end the call and avoid transfer; semantically appropriate | No Digital Arrest-specific emergency response test | Targeted implementation and test are absent | **PENDING** |
| 8 | `online-shopping-fraud` | `unauthorized_transaction` or `impersonation` by payment pattern (proposed) | Original ID and proposed scenario mapping are untested | Data is appropriate: platform/seller, bank/payment provider, 1930, cybercrime portal | No shopping-specific emergency response test | Targeted implementation/test is absent | **PENDING** |
| 9 | `loan-app-fraud` | None established | Original ID unsupported; no suitable loan-app normalization exists | Data identifies illegal lending risks, but emergency implementation has no loan-specific enforcement guidance | No suitable targeted test exists | **UNRESOLVED:** may include harassment/privacy, illegal lending, unauthorized debit, or data misuse | **UNRESOLVED** |
| 10 | `qr-payment-request-scam` | `upi_fraud` for UPI collect/QR; no suitable current mapping for card/wallet/other payments | Original ID and proposed mapping are untested | Category data correctly says QR scanning/UPI collect can initiate a payment | UPI and generic payment-mode tests exist; no QR-specific test | A frontend/API adapter must distinguish UPI QR/payment requests from other modes | **PENDING** |
| 11 | `social-media-impersonation` | `account_takeover` if account was compromised; `impersonation` if a fake profile (proposed) | Original ID and proposed split are untested | Data is appropriate for platform reporting, password/2FA, warning contacts | Only generic impersonation/account-takeover tests exist | Explicit scenario split and test are missing | **PENDING** |
| 12 | `sim-swapping-fraud` | No suitable normalized backend fraud alias in the audited implementation | Original ID is unsupported; proposed `account_takeover` would require explicit scenario mapping and would not itself identify a telecom compromise | Data appropriately tells the user to contact the telecom operator and secure accounts | No SIM-swap or telecom-specific test | Telecom compromise must remain distinct from completed account takeover | **UNRESOLVED** |

The category library itself contains no executable category-routing logic. Direct original-ID API tests returned `fraud_type and payment_mode must be supported values.` for all 12.

## 2. RBI Guidance and Reporting Deadlines

### Verified official sources

- National Cyber Crime Reporting Portal: https://cybercrime.gov.in/
- RBI homepage: https://www.rbi.org.in/
- RBI Complaint Management System: https://cms.rbi.org.in/

The portal and RBI CMS are reachable official websites. The implementation also uses 1930, but the repository and these reports do not contain an official 1930 URL or statute-level source; 1930 is a public reporting instruction rather than an RBI liability source.

### Application implementation

- The API requires incident date and local time.
- Naive transaction times are interpreted as IST.
- Aware timestamps are converted to IST before the 1 January 2027 boundary.
- Pre-cutoff:
  - Commercial banks and several other supported categories use `RBI/2017-18/15; DBR.No.Leg.BC.78/09.07.005/2017-18`.
  - Unknown bank categories remain unconfirmed.
  - Local Area Banks are explicitly unconfirmed for pre-2027 guidance.
- Post-cutoff:
  - The implementation contains distinct category-specific 2026 direction numbers. **UNVERIFIED:** those numbers and the associated direction titles/effective dates have not been supported by official RBI source documents in this audit.
- Liability and compensation text are explicitly conditional in the implementation and state that no recovery/refund/zero-liability outcome is guaranteed. **UNVERIFIED:** the implemented compensation figures and legal/compensation claims must not be presented as established facts until official RBI source documents are checked.

### Reporting deadlines implemented

The implementation contains the following application text; it is not independent legal verification:

- Immediate bank report and 1930/portal report.
- Pre-2027 third-party breach: three working days from receiving the bank's communication for zero liability, four-to-seven working-day capped liability, and board policy after seven working days.
- Post-cutoff third-party breach: five calendar days from occurrence (**UNVERIFIED** against official 2026 RBI source documents).
- Customer negligence: liability until reporting.
- Bank negligence or deficiency: zero liability/reversal regardless of reporting.
- Potential compensation: the implementation says 85% of net loss or ₹25,000, whichever is less, subject to the application's listed eligibility and assessment conditions (**UNVERIFIED** against official RBI source documents).

These are application summaries. The exact 2026 RBI direction PDFs and the stated compensation clause were not independently supplied with source URLs in the repository.

### Missing or unverified information

- The repository names 2026 RBI direction numbers but provides no direct PDF URLs or publication dates/effective dates.
- The one-year compensation boundary is implemented conservatively and anniversary-day behavior is explicitly undecided. This is appropriate, but it is not independent legal verification.
- “Working days” versus “calendar days” are handled only as written text; no bank-holiday or bank-communication date calculation exists.
- The incident date/time is required, but no field for the date the bank sent the transaction alert is required. That date is important for the pre-2027 working-day rule.
- No 1930 official URL, service availability statement, or jurisdictional routing claim is stored.

**Potentially misleading/unsupported claim risk:** The 2026 direction titles/numbers and 85%/₹25,000 compensation summary should be verified against the official RBI PDFs before public or production use. The code's warning does not cure an incorrect source summary.

## 3. Evidence Checklist and Response Tracker

### Checklist implementation

The `checklist_letter.json` file contains 10 items. Backend `_load_resources()` validates that the checklist exists, is non-empty, and every item is an object with a non-empty label. `/api/emergency-response` returns `evidence_checklist.items`.

The 10 items cover transaction ID/UTR, amount, date/time, optional bank complaint number, optional 1930 acknowledgement, screenshots, scam identifiers, masked account details, security actions, and supporting evidence.

**Checklist rendering:** FAIL/UNAVAILABLE — no frontend checklist UI exists in this repository.

**Missing/malformed data:** Backend service tests exist for malformed/missing checklist data and raise a controlled `EmergencyResponseDataError`. There is no frontend fallback because no frontend integration exists.

**Progress representation:** PENDING/UNAVAILABLE — no model, completion flags, progress bar, or percentage implementation was found.

**Response tracker:** FAIL — no route, UI, state model, timestamp, action recording, reset, or persistence implementation was found.

**State changes and persistence:** FAIL/UNAVAILABLE — no `localStorage`, database incident store, or response-tracker state was found.

**Errors:** The backend loader has controlled JSON/resource errors; UI error handling is unavailable.

## 4. Complaint Letter and PDF Workflow

### Verified workflow

The local API/test suite verified:

1. Required fields are `customer_name`, `bank_name`, `masked_account`, `transaction_date`, `amount`, `utr_id`, and `incident_summary`.
2. `contact_details` is optional and is appended to the letter when present.
3. `/api/generate-letter` returns `{"success": true, "data": {"letter_text": ...}}`.
4. Account numbers are masked to retain at most four digits.
5. `/api/download-letter` receives `letter_text` and can return an in-memory PDF.
6. PDF response status 200, MIME `application/pdf`, attachment filename `fraud-complaint-letter.pdf`, valid `%PDF` signature, and readable pages are tested.

**Editable letter:** PENDING in frontend terms — the backend returns plain text, but no repository frontend renders or edits `letter_text`.

**Current edited-letter Blob download:** PENDING/UNAVAILABLE — no frontend download implementation was found.

### Validation and privacy

- Missing, wrong-type, empty, and excessively long fields are rejected.
- Invalid dates and amounts are rejected.
- Direct PDF text is capped at 12,000 characters.
- Sensitive keys including OTP/PIN/CVV/password/credential variants are rejected.
- Credential assignments in text are rejected.
- Ordinary prose that only mentions a credential label without a value is allowed.
- Account numbers are masked/redacted in generated letters and PDFs.
- Letter/PDF generation is in memory and tests verify no PDF file is written.
- `MAX_CONTENT_LENGTH` limits all relevant API requests to 64 KB.

**Privacy status:** PASS for implemented backend behavior.

## 5. Golden Hour API Integration

| Check | Result |
|---|---|
| `/api/emergency-response` POST contract | PASS locally |
| Required fields: fraud_type, payment_mode, transaction_date, transaction_time | PASS |
| Optional bank_category | PASS |
| Invalid/missing date and time | PASS |
| Unsupported bank categories | PASS |
| Unknown fraud/payment values | **PENDING integration:** The API returns 400 for unknown values and for unadapted frontend IDs; explicit proposed mappings have not all been tested |
| `/api/generate-letter` POST contract | PASS |
| Required and optional letter details | PASS |
| `/api/download-letter` POST contract | PASS |
| PDF MIME/content | PASS |
| 64 KB/413 handling | PASS |
| 415/400/500 JSON handling | PASS |
| Existing ScamLens URL/message APIs | PASS |

Exact Windows test invocation: `& '.\venv\Scripts\python.exe' -m unittest discover -s tests -v`

Discovery scope: only `tests/` was passed as the discovery start directory; unittest discovered test modules under that scope. This was run once against commit `f9207c9f4b24eb34713368931399f21bd4574a1e` and its worktree.

Exact current result: **122 tests run, 122 passed, 0 failed, 0 errors**.

Test-count reconciliation: a previously reported 138-test result is not comparable until the prior command, discovery scope, revision/branch, and test files are identified and rerun. It must not be combined with or substituted for the current 122-test result. No 138-test evidence was available in this audited session.

Exact benchmark result: **60/60 passed, 100% synthetic agreement**. This benchmark does not establish real-world fraud accuracy.

Live deployment result: homepage GET 200. Live GET probes for `/api/emergency-response`, `/api/generate-letter`, and `/api/download-letter` returned 404. Those responses do not establish live POST availability or unavailability because no live POST requests were made.

## 6. Outstanding Red Flags

- All 12 original frontend category IDs fail local API normalization.
- Live POST availability and live Golden Hour UI presence remain UNVERIFIED; GET 404 responses cannot establish POST unavailability.
- There is no frontend evidence checklist or response tracker.
- There is no frontend complaint letter editor or Blob/PDF download.
- Loan App Fraud remains unresolved.
- Digital Arrest and Online Shopping emergency flows lack targeted tests.
- Specific 2026 RBI direction PDFs and exact effective dates are unverified in source evidence.
- Telecom guidance is present in the fraud-data text for SIM swapping, but the emergency API has no SIM-swap category and no tested telecom branch.
