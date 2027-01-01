# FraudShield Remaining Issues

## Critical

### ISSUE-001 — Live Golden Hour deployment status is unverified

- **Description:** Live Golden Hour frontend status and live POST availability are not established.
- **Evidence:** Live HTTP GET probes on 31 December 2026 returned homepage 200 and 404 for `/api/emergency-response`, `/api/generate-letter`, and `/api/download-letter`. These routes are POST-only; GET 404 responses do not prove POST unavailability. No live Golden Hour frontend was found on the audited homepage.
- **Impact:** Public/demo usage remains UNVERIFIED until live POST and browser integration tests are completed.
- **Recommended action:** Make live POST test requests and browser checks against the exact deployed revision before claiming availability.
- **Priority:** Critical

### ISSUE-002 — All 12 frontend category IDs are rejected by backend normalization

- **Description:** Direct API probes show that all 12 original `data/fraud_types.json` IDs are unsupported until adapted; this does not determine whether Gaurav's proposed normalized mappings are suitable.
- **Evidence:** `/api/emergency-response` only normalizes a small alias set such as `upi fraud`, `phishing`, `account takeover`, and `impersonation`. All 12 original-ID probe requests returned HTTP 400.
- **Impact:** The 12-category data cannot be used end-to-end without explicit adapters.
- **Recommended action:** Test each proposed adapter and normalized backend value independently; do not infer success or invalidity solely from the original-ID 400.
- **Priority:** Critical

### ISSUE-003 — Complaint-letter frontend and PDF Blob workflow are absent

- **Description:** Backend endpoints exist, but the repository frontend has no form, editable textarea, fetch-to-Blob download, or PDF handling.
- **Evidence:** Static source search found no Golden Hour, letter, Blob, or download integration.
- **Impact:** The complete complaint/PDF workflow cannot be demonstrated through the UI.
- **Recommended action:** Build a minimal frontend editor and use `response.blob()` plus `application/pdf` validation and object-URL download.
- **Priority:** Critical

## Major

### ISSUE-004 — Response tracker is unimplemented

- **Description:** No response-tracker route, UI, state model, timestamps, or persistence exists.
- **Evidence:** Source search found no localStorage or tracker implementation.
- **Impact:** Users cannot mark actions complete or retain progress.
- **Recommended action:** Define privacy-safe state and implement progress UI, timestamps, reset, and persistence.
- **Priority:** Major

### ISSUE-005 — Evidence checklist has no frontend rendering/progress

- **Description:** Backend data and API return 10 items, but no frontend checklist or progress state exists.
- **Evidence:** `/api/emergency-response` includes backend checklist data; no frontend integration was found.
- **Impact:** The evidence workflow is not usable as a complete feature.
- **Recommended action:** Render item/required fields with safe malformed-data fallbacks and persist progress explicitly.
- **Priority:** Major

### ISSUE-006 — Loan App Fraud remains unresolved

- **Description:** No suitable backend fraud normalization or loan-specific emergency implementation exists.
- **Evidence:** Original `loan-app-fraud` is rejected and no test or subtype covers it.
- **Impact:** Incorrect mapping could give generic or misleading guidance.
- **Recommended action:** Keep UNRESOLVED until an implementation can distinguish unauthorized debit, harassment/privacy misuse, illegal lender conduct, and recovery steps.
- **Priority:** Major

### ISSUE-007 — SIM swapping is not distinct from account takeover

- **Description:** The backend has no SIM-swap fraud alias and only generic account-takeover/malware guidance.
- **Evidence:** `sim-swapping-fraud` returns 400; no telecom-specific test exists.
- **Impact:** It could misclassify telecom compromise or omit operator restoration steps.
- **Recommended action:** Add a distinct `sim_swap` category and separate telecom reporting, number restoration, bank, and account-security actions.
- **Priority:** Major

### ISSUE-008 — QR guidance is not distinguished across payment modes

- **Description:** The category can involve UPI or non-UPI payment methods, but no QR-specific adapter exists.
- **Evidence:** Original `qr-payment-request-scam` is rejected; backend UPI and payment-mode normalization is separate.
- **Impact:** A non-UPI QR event could be incorrectly presented as UPI.
- **Recommended action:** Add explicit UPI QR, card/merchant QR, payment request, and unknown-payment branches.
- **Priority:** Major

### ISSUE-009 — 2026 RBI directions are not independently source-linked

- **Description:** The implementation names 2026 direction numbers and compensation terms but repository data only links generic RBI sources. These claims remain UNVERIFIED.
- **Evidence:** `services/emergency_response.py` contains direction titles/numbers but no direct official PDF URLs.
- **Impact:** Incorrect or outdated circular summaries could mislead users.
- **Recommended action:** Attach official PDF URLs, effective dates, last-reviewed date, and legal disclaimer.
- **Priority:** Major

## Minor

### ISSUE-010 — Digital Arrest guidance lacks targeted testing

- **Description:** Category data exists, but no Digital Arrest-specific emergency response test exists.
- **Evidence:** Test suite covers generic impersonation but not this category.
- **Impact:** Semantic regressions may pass unnoticed.
- **Recommended action:** Add the category alias and a focused response test.
- **Priority:** Minor

### ISSUE-011 — Online Shopping guidance lacks targeted testing

- **Description:** Category data exists, but no shopping-specific emergency test exists.
- **Evidence:** Test suite lacks seller/platform and unauthorized-payment scenarios for this category.
- **Impact:** Guidance could omit the seller/platform step or use the wrong payment mode.
- **Recommended action:** Add targeted tests for platform, bank/payment-provider, and charge-dispute scenarios.
- **Priority:** Minor

### ISSUE-012 — 1930 official source link is missing

- **Description:** Guidance names 1930 but has no official source URL or jurisdictional availability details.
- **Evidence:** `golden_hour.json` and emergency service include text but only link cybercrime.gov.in.
- **Impact:** Users may not reach the intended official assistance channel.
- **Recommended action:** Add an official source URL where available and display it as guidance rather than a guarantee.
- **Priority:** Minor

## Incomplete Features

- Golden Hour frontend category/payment/bank/time form.
- Evidence checklist UI.
- Response tracker.
- Complaint-letter editor UI.
- PDF Blob download UI.
- Live deployment of local Golden Hour routes.
- Complete 12-category adapter.

## Unverified Functionality

- Live category selection.
- Live checklist progress/persistence.
- Live response tracker state.
- Live letter edit-before-download.
- Live PDF download in browser.
- Telecom-operator reporting UI.
- Official 2026 RBI PDF source text.
- Real-world fraud-classification accuracy.

## External Dependencies

- Render/live deployment revision.
- cybercrime.gov.in availability.
- 1930 availability.
- Bank-specific helpline and dispute processes.
- RBI CMS availability.
- Official RBI direction publication and effective dates.
- ReportLab, uharfbuzz, and pypdf local dependencies.
- Telecom operator processes for SIM compromise.

## Demo Risks

1. **High:** Do not demo public/live Golden Hour POST routes until live POST tests confirm availability.
2. **High:** Do not claim all 12 categories work—the original IDs do not normalize.
3. **High:** Do not claim the live checklist or tracker exists.
4. **Medium:** Do not claim the live complaint/PDF UI exists.
5. **Medium:** Do not state that the RBI compensation is guaranteed.
6. **Medium:** Do not claim real-world accuracy from the 60-message benchmark.
7. **Medium:** Use synthetic names and masked account values only.
