# FraudShield Demo Video Script

**Target:** under 3 minutes
**Format:** Local verified demo; disclose if the public deployment does not include Golden Hour APIs

## 0:00–0:18 — Problem

"Cyber fraud victims often lose time in the first minutes after a transaction. They must secure the account, preserve evidence, contact the bank, and report the incident. We built FraudShield to keep those actions clear and organized."

## 0:18–0:38 — FraudShield

"This is FraudShield, an Indian cyber-fraud assistance application. In the audited local implementation, it offers explainable URL and suspicious-message checks, along with a local Golden Hour API for emergency guidance."

Demo the existing home page and run one benign and one suspicious message/URL check.

## 0:38–1:05 — Emergency Guidance

"After a suspected financial fraud, the emergency API requires the fraud type, payment mode, incident date, and time. It returns five immediate steps: contact the bank, call 1930 and use cybercrime.gov.in, secure accounts, preserve evidence, and follow up."

Show a synthetic UPI emergency response from the local test client or an independently verified live POST endpoint.

Mention: "The response is conditional and does not promise recovery or zero liability."

## 1:05–1:25 — Evidence Checklist

"The backend also returns a 10-point evidence checklist covering UTR or transaction ID, amount, date and time, screenshots, suspicious identifiers, account details, security actions, and follow-up acknowledgements."

Be careful not to claim an interactive frontend checklist is visible. Say: "The checklist is a backend data/API capability in the audited revision, and the frontend checklist remains pending."

## 1:25–1:55 — Complaint Letter

"For a bank complaint, the user supplies a customer name, bank name, masked account number, transaction date, amount, UTR, incident summary, and optional contact details."

Submit synthetic details to `/api/generate-letter`. Show the returned `letter_text`.

"The result is plain editable text. The backend masks the account and rejects OTP, PIN, CVV, password, and credential-like values."

## 1:55–2:25 — PDF Download

"The `/api/download-letter` endpoint accepts the edited text and returns an in-memory PDF with `application/pdf`. The current implementation has been tested for a valid PDF signature, attachment filename, readable page, masking, and no disk persistence."

Do not claim a browser download unless the frontend is present and live-browser-tested. Otherwise say: "The PDF endpoint is locally verified, while the audited repository frontend does not provide an editable Blob-download flow."

## 2:25–2:50 — Limitations and Closing

"The public deployment's Golden Hour POST availability has not been established because the audit used only GET probes. Pull request #14 is open and not merged, and the audited revision does not yet verify all 12 frontend category adapters. Those limitations are intentionally visible rather than assumed as implemented."

"In conclusion, FraudShield provides verified local API capabilities for immediate guidance, evidence organization, complaint drafting, and PDF generation, while preserving the original ScamLens checks. We are ready to demonstrate the implemented functionality and the remaining integration work transparently."
