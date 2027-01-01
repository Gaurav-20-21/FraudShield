const urlInput = document.getElementById("url-input");
const msgInput = document.getElementById("msg-input");
const checkBtn = document.getElementById("check-btn");
const clearBtn = document.getElementById("clear-btn");
const riskBadge = document.getElementById("risk-badge");
const resultText = document.getElementById("result-text");

const VALID_LEVELS = ["low", "medium", "high"];

function setBadgeState(label, levelClass) {
  riskBadge.className = "badge";
  if (levelClass) {
    riskBadge.classList.add(levelClass);
  }
  riskBadge.textContent = label;
}

function scrollToResult() {
  const resultEl = document.getElementById("result");
  if (resultEl) {
    resultEl.scrollIntoView({ behavior: "smooth" });
  }
}

function getLevelFromScore(score) {
  if (score >= 60) return "High";
  if (score >= 30) return "Medium";
  return "Low";
}

function uniqueList(arr) {
  return [
    ...new Set(
      arr.map((s) => (typeof s === "string" ? s.trim() : s)).filter(Boolean)
    ),
  ];
}

function normalizeStringEntries(entries, fieldLabel, sourceLabel) {
  if (!Array.isArray(entries)) {
    const err = new Error(
      `Malformed ${fieldLabel} received from ${sourceLabel} check.`
    );
    err.kind = "invalid_payload";
    throw err;
  }

  const cleaned = [];
  for (const entry of entries) {
    if (typeof entry !== "string") {
      const err = new Error(
        `Invalid ${fieldLabel} entry received from ${sourceLabel} check.`
      );
      err.kind = "invalid_payload";
      throw err;
    }

    const trimmed = entry.trim();
    if (trimmed) {
      cleaned.push(trimmed);
    }
  }

  return [...new Set(cleaned)];
}

function normalizeUrlForMatch(rawUrl) {
  const trimmed = rawUrl.trim();
  if (!trimmed) {
    return "";
  }

  const hasScheme = /^[a-z][a-z0-9+.-]*:\/\//i.test(trimmed);
  const candidate = hasScheme ? trimmed : `https://${trimmed}`;

  try {
    const parsed = new URL(candidate);
    const protocol = parsed.protocol.toLowerCase();
    const host = parsed.hostname.toLowerCase();
    const portPart = parsed.port ? `:${parsed.port}` : "";
    const path = parsed.pathname.replace(/\/+$/, "");
    const queryPart = parsed.search || "";
    const hashPart = parsed.hash || "";

    return `${protocol}//${host}${portPart}${path}${queryPart}${hashPart}`;
  } catch {
    return trimmed
      .replace(/^([a-z][a-z0-9+.-]*:\/\/)?[^/?#\s@]+@/i, "$1")
      .replace(/\/+$/, "");
  }
}

function extractUrlTokens(text) {
  const matches = text.match(/https?:\/\/[^\s<>()]+|www\.[^\s<>()]+/gi) || [];
  return matches
    .map((token) => token.replace(/^["'`(\[]+|["'`.,!?;:)\]]+$/g, ""))
    .filter(Boolean);
}

function stripDuplicateUrl(rawMsg, rawUrl) {
  if (!rawMsg || !rawUrl) {
    return rawMsg;
  }

  let cleaned = rawMsg.split(rawUrl).join(" ");

  const normalizedTarget = normalizeUrlForMatch(rawUrl);
  const urlTokens = extractUrlTokens(cleaned);

  for (const token of urlTokens) {
    if (normalizeUrlForMatch(token) === normalizedTarget) {
      cleaned = cleaned.split(token).join(" ");
    }
  }

  return cleaned.replace(/\s+/g, " ").trim();
}

function validateApiResponse(data, sourceLabel) {
  if (!data || typeof data !== "object") {
    const err = new Error(`Malformed response from ${sourceLabel} check.`);
    err.kind = "invalid_payload";
    throw err;
  }

  const score = data.score;
  if (
    typeof score !== "number" ||
    !Number.isFinite(score) ||
    score < 0 ||
    score > 100
  ) {
    const err = new Error(
      `Invalid score received from ${sourceLabel} check (expected 0–100).`
    );
    err.kind = "invalid_payload";
    throw err;
  }

  const levelRaw = typeof data.level === "string" ? data.level.trim() : "";
  if (!VALID_LEVELS.includes(levelRaw.toLowerCase())) {
    const err = new Error(
      `Invalid risk level received from ${sourceLabel} check.`
    );
    err.kind = "invalid_payload";
    throw err;
  }

  const rawNextSteps = data.next_steps ?? data.nextSteps;
  const reasons = normalizeStringEntries(data.reasons, "reasons", sourceLabel);
  const next_steps = normalizeStringEntries(
    rawNextSteps,
    "next steps",
    sourceLabel
  );

  return {
    score,
    level: getLevelFromScore(score),
    reasons,
    next_steps,
  };
}

async function postJson(url, payload, sourceLabel) {
  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    const netErr = new Error(
      "Could not reach backend. Make sure app.py is running."
    );
    netErr.kind = "network";
    throw netErr;
  }

  let data;
  try {
    data = await response.json();
  } catch {
    const parseErr = new Error(
      response.ok
        ? `Received invalid JSON from the ${sourceLabel} check.`
        : `Server returned an invalid response (HTTP ${response.status}).`
    );
    parseErr.kind = "invalid_json";
    parseErr.status = response.status;
    throw parseErr;
  }

  if (!response.ok) {
    const detail = data?.error || data?.message || "";
    const httpErr = new Error(
      detail || `Request failed with status ${response.status}.`
    );
    httpErr.kind = "http";
    httpErr.status = response.status;
    throw httpErr;
  }

  return validateApiResponse(data, sourceLabel);
}

function buildSection(titleText, bgColor, borderColor, items, fallbackText) {
  const box = document.createElement("div");
  box.style.cssText = `padding: 12px 14px; margin-bottom: 12px; background: ${bgColor}; border-left: 4px solid ${borderColor}; border-radius: 8px;`;

  const heading = document.createElement("strong");
  heading.style.cssText =
    "display: block; margin-bottom: 6px; color: #f8fafc;";
  heading.textContent = titleText;

  const list = document.createElement("ul");
  list.style.cssText =
    "margin: 0 0 0 18px; padding: 0; color: #e2e8f0; line-height: 1.6;";

  const entries =
    Array.isArray(items) && items.length ? items : [fallbackText];

  entries.forEach((entry) => {
    const li = document.createElement("li");
    li.textContent = String(entry);
    list.appendChild(li);
  });

  box.append(heading, list);
  return box;
}

function buildErrorBanner(messages) {
  const box = document.createElement("div");
  box.style.cssText =
    "padding: 10px 14px; margin-bottom: 12px; background: rgba(245, 158, 11, 0.12); border-left: 4px solid #f59e0b; border-radius: 8px; color: #fde68a; font-size: 14px;";

  const heading = document.createElement("strong");
  heading.style.cssText = "display: block; margin-bottom: 4px;";
  heading.textContent = "⚠️ Partial check warning:";

  const list = document.createElement("ul");
  list.style.cssText = "margin: 0 0 0 18px; padding: 0; line-height: 1.5;";

  messages.forEach((msg) => {
    const li = document.createElement("li");
    li.textContent = msg;
    list.appendChild(li);
  });

  box.append(heading, list);
  return box;
}

async function analyzeInputs() {
  const rawUrl = urlInput.value.trim();
  const rawMsg = msgInput.value.trim();

  if (!rawUrl && !rawMsg) {
    setBadgeState("No Input Provided", "badge-medium");
    resultText.textContent = "Please paste a link or suspicious message first.";
    scrollToResult();
    return;
  }

  setBadgeState("Checking...", "badge-medium");
  resultText.textContent = "Talking to FraudShield backend...";

  try {
    const tasks = [];
    const messageToCheck = stripDuplicateUrl(rawMsg, rawUrl);

    if (messageToCheck) {
      tasks.push({
        label: "Message",
        promise: postJson(
          "/api/check-message",
          { message: messageToCheck },
          "message"
        ),
      });
    }

    if (rawUrl) {
      tasks.push({
        label: "URL",
        promise: postJson("/api/check-url", { url: rawUrl }, "URL"),
      });
    }

    if (tasks.length === 0) {
      setBadgeState("No Input Provided", "badge-medium");
      resultText.textContent =
        "Please paste a link or suspicious message first.";
      scrollToResult();
      return;
    }

    const settled = await Promise.allSettled(tasks.map((t) => t.promise));

    const successes = [];
    const failures = [];

    settled.forEach((outcome, idx) => {
      if (outcome.status === "fulfilled") {
        successes.push(outcome.value);
      } else {
        failures.push({
          label: tasks[idx].label,
          error: outcome.reason,
        });
      }
    });

    if (successes.length === 0) {
      const firstErr = failures[0]?.error;
      if (firstErr?.kind === "network") {
        setBadgeState("Connection Error", "badge-high");
        resultText.textContent =
          "Could not reach backend. Make sure app.py is running.";
      } else if (
        firstErr?.kind === "invalid_json" ||
        firstErr?.kind === "invalid_payload"
      ) {
        setBadgeState("Invalid Response", "badge-medium");
        resultText.textContent =
          firstErr.message || "Received an invalid response from the server.";
      } else if (firstErr?.kind === "http") {
        setBadgeState(
          firstErr.status === 400 ? "Invalid Input" : "Request Error",
          firstErr.status === 400 ? "badge-medium" : "badge-high"
        );
        resultText.textContent =
          firstErr.message ||
          `Request failed (HTTP ${firstErr.status ?? "error"}).`;
      } else {
        setBadgeState("Error", "badge-high");
        resultText.textContent =
          firstErr?.message ||
          "Something went wrong while analyzing your input.";
      }
      scrollToResult();
      return;
    }

    const combinedScore = Math.max(...successes.map((item) => item.score));
    const levelText = getLevelFromScore(combinedScore);
    const reasons = uniqueList(successes.flatMap((item) => item.reasons));
    const seenSteps = new Set();
    const next_steps = successes
      .flatMap((item) => item.next_steps)
      .filter((step) => {
        const key = String(step || "")
          .toLowerCase()
          .replace(/\bplease\b/g, " ")
          .replace(/[^\p{L}\p{M}\p{N}\s]/gu, " ")
          .replace(/\s+/g, " ")
          .trim();
        if (!key || seenSteps.has(key)) return false;
        seenSteps.add(key);
        return true;
      });

    const level = levelText.toLowerCase();
    const partialTag = failures.length > 0 ? " • Partial" : "";
    if (level === "high") {
      setBadgeState(`High Risk (${combinedScore}/100)${partialTag}`, "badge-high");
    } else if (level === "low") {
      setBadgeState(`Low Risk (${combinedScore}/100)${partialTag}`, "badge-low");
    } else {
      setBadgeState(
        `Medium Risk (${combinedScore}/100)${partialTag}`,
        "badge-medium"
      );
    }

    const barColor =
      level === "high" ? "#ef4444" : level === "low" ? "#22c55e" : "#f59e0b";

    resultText.textContent = "";
    const isCombined = tasks.length === 2;
    if (isCombined) {
      const combinedLabel = document.createElement("div");
      combinedLabel.style.cssText =
        "display: inline-block; margin: 4px 0 12px 0; padding: 4px 10px; font-size: 12px; font-weight: 600; color: #38bdf8; background: rgba(56, 189, 248, 0.12); border: 1px solid rgba(56, 189, 248, 0.35); border-radius: 999px;";
      combinedLabel.textContent = "Combined Analysis: Message + URL";
      resultText.appendChild(combinedLabel);
    }

    if (failures.length > 0) {
      const warningMessages = failures.map(
        (f) => `${f.label} check failed: ${f.error?.message || "Unknown error"}`
      );
      resultText.appendChild(buildErrorBanner(warningMessages));
    }

    const scoreCard = document.createElement("div");
    scoreCard.style.cssText =
      "margin: 14px 0 18px 0; padding: 12px; background: rgba(15, 23, 42, 0.6); border-radius: 10px;";

    const scoreHeader = document.createElement("div");
    scoreHeader.style.cssText =
      "display: flex; justify-content: space-between; font-size: 14px; margin-bottom: 8px;";

    const scoreLabel = document.createElement("span");
    scoreLabel.style.color = "#cbd5e1";
    scoreLabel.textContent = "Risk Score";

    const scoreValue = document.createElement("strong");
    scoreValue.style.color = barColor;
    scoreValue.style.fontSize = "15px";
    scoreValue.textContent = `${combinedScore}/100`;

    scoreHeader.append(scoreLabel, scoreValue);

    const barTrack = document.createElement("div");
    barTrack.style.cssText =
      "width: 100%; height: 10px; background: #1e293b; border-radius: 999px; overflow: hidden;";

    const barFill = document.createElement("div");
    barFill.style.cssText = `width: ${combinedScore}%; height: 100%; background: ${barColor}; border-radius: 999px;`;

    barTrack.appendChild(barFill);
    scoreCard.append(scoreHeader, barTrack);

    const reasonsFallback =
      level === "low"
        ? "No common suspicious patterns detected."
        : "No specific red flags reported.";

    const reasonsBox = buildSection(
      "⚠️ Why it was flagged:",
      "rgba(239, 68, 68, 0.08)",
      "#ef4444",
      reasons,
      reasonsFallback
    );

    const stepsBox = buildSection(
      "✅ What you should do next:",
      "rgba(34, 197, 94, 0.08)",
      "#22c55e",
      next_steps,
      "Stay cautious and verify before clicking."
    );

    resultText.append(scoreCard, reasonsBox, stepsBox);

    if (level === "low") {
      const disclaimer = document.createElement("p");
      disclaimer.style.cssText =
        "margin: 10px 2px 0; font-size: 13px; color: #94a3b8; line-height: 1.5;";
      disclaimer.textContent =
        "Disclaimer: Automated checks can miss scams. A Low Risk score does not guarantee that a link or message is safe—always verify independently.";
      resultText.appendChild(disclaimer);
    }
  } catch (err) {
    setBadgeState("Error", "badge-high");
    resultText.textContent =
      err?.message || "Something went wrong while analyzing your input.";
  }

  scrollToResult();
}

function clearInputs() {
  urlInput.value = "";
  msgInput.value = "";
  setBadgeState("Awaiting Input", "");
  resultText.textContent =
    "Run a check above to see detected red flags and next steps.";
  urlInput.focus();
}

checkBtn.addEventListener("click", analyzeInputs);
clearBtn.addEventListener("click", clearInputs);

const TRACKER_STORAGE_KEY = "fraudshield_golden_hour_tracker_v1";

function initResponseTracker() {
  const tracker = document.getElementById("response-tracker");
  const progressEl = document.getElementById("tracker-progress");
  const resetBtn = document.getElementById("reset-tracker-btn");
  if (!tracker) return;

  const checkboxes = Array.from(
    tracker.querySelectorAll('input[type="checkbox"][data-step]')
  );

  function readState() {
    try {
      return JSON.parse(localStorage.getItem(TRACKER_STORAGE_KEY)) || {};
    } catch {
      return {};
    }
  }

  function writeState(state) {
    try {
      localStorage.setItem(TRACKER_STORAGE_KEY, JSON.stringify(state));
    } catch {
      // Ignore storage quota/privacy-mode errors
    }
  }

  function formatTimestamp(isoString) {
    if (!isoString) return "";
    const parsed = new Date(isoString);
    return Number.isNaN(parsed.getTime()) ? isoString : parsed.toLocaleString();
  }

  function getOrCreateStampEl(cb) {
    const step = cb.dataset.step;
    const container = cb.closest("label") || cb.parentElement;
    if (!container) return null;
    let stampEl = container.querySelector(`[data-tracker-timestamp="${step}"]`);
    if (!stampEl) {
      stampEl = document.createElement("span");
      stampEl.dataset.trackerTimestamp = step;
      stampEl.style.cssText = "margin-left: 8px; font-size: 12px; color: #94a3b8;";
      container.appendChild(stampEl);
    }
    return stampEl;
  }

  function renderStamp(cb, isoTimestamp) {
    const stampEl = getOrCreateStampEl(cb);
    if (!stampEl) return;
    if (cb.checked && isoTimestamp) {
      stampEl.textContent = `Completed: ${formatTimestamp(isoTimestamp)}`;
      stampEl.title = isoTimestamp;
    } else {
      stampEl.textContent = "";
      stampEl.removeAttribute("title");
    }
  }

  function updateProgress() {
    const checkedCount = checkboxes.filter((cb) => cb.checked).length;
    if (progressEl) {
      progressEl.textContent = `${checkedCount} of ${checkboxes.length} steps completed`;
    }
  }

  const saved = readState();
  checkboxes.forEach((cb) => {
    const entry = saved[cb.dataset.step];
    const isoTimestamp =
      typeof entry === "string"
        ? entry
        : entry && typeof entry === "object" && entry.completedAt
          ? entry.completedAt
          : "";
    cb.checked = Boolean(isoTimestamp || entry === true);
    renderStamp(cb, isoTimestamp);

    cb.addEventListener("change", () => {
      const next = readState();
      if (cb.checked) {
        const nowIso = new Date().toISOString();
        next[cb.dataset.step] = nowIso;
        renderStamp(cb, nowIso);
      } else {
        delete next[cb.dataset.step];
        renderStamp(cb, "");
      }
      writeState(next);
      updateProgress();
    });
  });

  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      checkboxes.forEach((cb) => {
        cb.checked = false;
        renderStamp(cb, "");
      });
      try {
        localStorage.removeItem(TRACKER_STORAGE_KEY);
      } catch {
        // Ignore storage errors
      }
      updateProgress();
    });
  }

  updateProgress();
}

function initEmergencyToggle() {
  const toggleBtn = document.getElementById("toggle-emergency-btn");
  const details = document.getElementById("emergency-details");
  if (!toggleBtn || !details) return;

  toggleBtn.addEventListener("click", () => {
    const isHidden = details.hasAttribute("hidden");
    if (isHidden) {
      details.removeAttribute("hidden");
      toggleBtn.textContent = "Hide emergency steps";
    } else {
      details.setAttribute("hidden", "");
      toggleBtn.textContent = "Yes, I've faced fraud — show steps";
    }
  });
}

async function postJsonRaw(url, payload) {
  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new Error("Could not reach backend. Make sure app.py is running.");
  }

  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(
      response.ok
        ? "Received invalid JSON from server."
        : `Server returned an invalid response (HTTP ${response.status}).`
    );
  }

  if (!response.ok) {
    throw new Error(
      data?.error || data?.message || `Request failed (HTTP ${response.status}).`
    );
  }

  return data;
}

function mapFraudTypeFromMode(mode) {
  switch (mode) {
    case "UPI":
    case "UPI / Instant Transfer":
      return "upi_fraud";
    case "Debit Card":
    case "Credit Card":
      return "card_fraud";
    case "Net Banking":
      return "net_banking_fraud";
    case "Wallet":
      return "wallet_fraud";
    default:
      return "financial_fraud";
  }
}

function normalizeTime24h(rawTime) {
  const trimmed = (rawTime || "").trim();
  if (/^\d{2}:\d{2}(:\d{2})?$/.test(trimmed)) {
    return trimmed.slice(0, 5);
  }
  const match = trimmed.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
  if (!match) return trimmed;
  let hours = Number(match[1]);
  const minutes = match[2];
  const period = match[3].toUpperCase();
  if (period === "PM" && hours < 12) hours += 12;
  if (period === "AM" && hours === 12) hours = 0;
  return `${String(hours).padStart(2, "0")}:${minutes}`;
}

function resolveFraudTypePayload(frontendCategoryId, paymentMode) {
  const mode = (paymentMode || "").trim().toLowerCase();

  switch (frontendCategoryId) {
    // Existing confirmed canonical values (unchanged)
    case "phishing":
    case "social engineering":
    case "impersonation":
    case "account takeover":
    case "malware":
    case "remote access scam":
    case "unauthorized transaction":
    case "card fraud":
    case "UPI fraud":
      return {
        frontend_fraud_category: frontendCategoryId,
        fraud_type: frontendCategoryId,
      };

    // 4. QR Code and Payment Request Scams
    case "qr_payment_scam":
      return {
        frontend_fraud_category: frontendCategoryId,
        fraud_type: mode === "upi" ? "UPI fraud" : null, // Other modes pending validation
      };

    // 5. SIM Swapping (account compromise -> account takeover; SIM-only -> no exact mapping)
    case "sim_swapping_account_compromise":
      return {
        frontend_fraud_category: frontendCategoryId,
        fraud_type: "account takeover",
      };
    case "sim_swapping_only":
      return {
        frontend_fraud_category: frontendCategoryId,
        fraud_type: null,
        requires_telecom_guidance: true,
      };

    // 3 & 6. Unresolved / Pending validation — do not hardcode
    case "loan_app_fraud":
    case "digital_arrest":
    case "online_shopping":
      return {
        frontend_fraud_category: frontendCategoryId,
        fraud_type: null,
      };

    default:
      return {
        frontend_fraud_category: frontendCategoryId,
        fraud_type: null,
      };
  }
}
function getEmergencyResolution() {
  const frontendCategoryId = document.getElementById("fraud-type")?.value || "";
  const paymentMode = document.getElementById("payment-mode")?.value || "";
  return resolveFraudTypePayload(frontendCategoryId, paymentMode);
}

function renderTelecomGuidance(targetEl, frontendCategoryId) {
  if (!targetEl) return;
  targetEl.innerHTML = `
    <div class="guidance-box telecom-guidance">
      <h4>SIM Swap / Telecom Guidance</h4>
      <p><strong>Status:</strong> Telecom-only handling required for <code>${frontendCategoryId}</code>. No unsupported fraud type was sent to the backend.</p>
      <ol>
        <li>Call your telecom operator immediately to block/reverse the SIM swap or MNP request.</li>
        <li>Request temporary call, SMS, and OTP barring if your number is compromised.</li>
        <li>Log out of email, banking, and UPI sessions from other devices and alert your bank.</li>
      </ol>
      <p class="disclaimer">RBI/bank refund or compensation is not guaranteed and depends on official bank &amp; RBI review.</p>
    </div>
  `;
}
function getEmergencyPayload() {
  const frontendCategoryId = document.getElementById("fraud-type")?.value || "";
  const paymentMode = document.getElementById("payment-mode")?.value || "";
  const resolved = resolveFraudTypePayload(frontendCategoryId, paymentMode);

  const payload = {
    frontend_fraud_category: resolved.frontend_fraud_category,
    payment_mode: paymentMode,
    transaction_date: document.getElementById("transaction-date")?.value || "",
    transaction_time: document.getElementById("transaction-time")?.value || "",
  };

  if (resolved.fraud_type) {
    payload.fraud_type = resolved.fraud_type;
  }

  return payload;
}

function getLetterPayload() {
  const rawAmount = document.getElementById("amount-lost")?.value.trim() || "";
  const parsedAmount = Number(rawAmount);

  return {
    details: {
      customer_name: document.getElementById("customer-name")?.value.trim() || document.getElementById("victim-name")?.value.trim() || "",
      bank_name: document.getElementById("bank-name")?.value.trim() || "",
      masked_account: document.getElementById("masked-account")?.value.trim() || document.getElementById("account-number")?.value.trim() || "",
      transaction_date: document.getElementById("transaction-date")?.value || "",
      amount: rawAmount !== "" && Number.isFinite(parsedAmount) ? parsedAmount : rawAmount,
      utr_id: document.getElementById("txn-id")?.value.trim() || "",
      incident_summary: document.getElementById("incident-summary")?.value.trim() || "",
    },
  };
}
function validateFormScope(ids) {
    for (const id of ids) {
      const el = document.getElementById(id);
      if (el && typeof el.reportValidity === "function" && !el.reportValidity()) {
        return false;
      }
    }
    return true;
  }

  function validateEmergencyPlanForm() {
    return validateFormScope([
      "fraud-type",
      "payment-mode",
      "incident-datetime",
    ]);
  }

  function validateLetterForm() {
    const form = document.getElementById("golden-hour-form");
    if (!form) return true;
    if (typeof form.reportValidity === "function" && !form.reportValidity()) {
      return false;
    }
    return true;
  }
function initEmergencyPlanForm() {
  const btn = document.getElementById("get-plan-btn");
  const resultEl = document.getElementById("emergency-plan-result");
  if (!btn || !resultEl) return;

  btn.addEventListener("click", async () => {
      if (!validateEmergencyPlanForm()) {
        return;
      }
      resultEl.removeAttribute("hidden");
      resultEl.textContent = "Generating your emergency action plan...";
      btn.disabled = true;

    try {
      const emergencyPayload = getEmergencyPayload();
      const resolution = getEmergencyResolution();
      if (resolution.requires_telecom_guidance) {
      renderTelecomGuidance(resultEl, resolution.frontend_fraud_category);
      btn.disabled = false;
      return;
      }
      if (!emergencyPayload.fraud_type) {
        resultEl.innerHTML = `
          <div class="guidance-box unsupported-guidance">
            <h4>Tailored Backend Guidance Unavailable</h4>
            <p><strong>Status:</strong> <code>${emergencyPayload.frontend_fraud_category}</code> is not mapped to a backend emergency plan yet. This is not a completed emergency plan.</p>
            <ol>
              <li>Contact your bank immediately to freeze cards, accounts, UPI handles, or net banking.</li>
              <li>Call the National Cyber Crime Helpline at <strong>1930</strong> right away.</li>
              <li>File a report at <strong>cybercrime.gov.in</strong> and keep screenshots, UTR/reference numbers, and call logs.</li>
            </ol>
            <p class="disclaimer">RBI/bank refund or compensation is not guaranteed and depends on official bank &amp; RBI review.</p>
          </div>
        `;
        btn.disabled = false;
        return;
      }

      const res = await postJsonRaw(
        "/api/emergency-response",
        emergencyPayload
      );
      const payload = res?.data || res || {};
      resultEl.textContent = "";

      const steps =
        payload.actions ||
        payload.steps ||
        payload.next_steps ||
        payload.plan ||
        [];
      const listItems = Array.isArray(steps)
        ? steps.map((s) => {
            if (typeof s === "string") return s;
            if (!s || typeof s !== "object") return "";
            const title = s.title || s.step || "";
            const detail =
              s.action || s.description || s.instruction || s.details || s.text || "";
            if (title && detail && detail !== title) {
              return `${title}: ${detail}`;
            }
            return detail || title || JSON.stringify(s);
          })
        : [];

      const box = buildSection(
        "🚨 Prioritized Golden Hour Steps:",
        "rgba(56, 189, 248, 0.08)",
        "#38bdf8",
        listItems,
        "Call 1930 immediately and contact your bank's official helpline."
      );
      resultEl.appendChild(box);

      const guidance = payload.reporting_guidance || {};
      const metaParts = [
        guidance.warning,
        guidance.helpline ? `Helpline: ${guidance.helpline}` : "",
        guidance.portal ? `Portal: ${guidance.portal}` : "",
      ].filter(Boolean);

      if (metaParts.length) {
        const meta = document.createElement("p");
        meta.style.cssText =
          "margin: 6px 2px 0; font-size: 13px; color: #cbd5e1;";
        meta.textContent = metaParts.join(" • ");
        resultEl.appendChild(meta);
      }

      const deadlines = payload.reporting_deadlines;
      if (deadlines && (Array.isArray(deadlines) ? deadlines.length : Object.keys(deadlines).length)) {
        const deadlineItems = Array.isArray(deadlines)
          ? deadlines.map((d) =>
              typeof d === "string"
                ? d
                : d?.label || d?.window || d?.deadline || d?.description || JSON.stringify(d)
            )
          : Object.entries(deadlines).map(([k, v]) => {
              if (typeof v === "string") return `${k}: ${v}`;
              if (Array.isArray(v)) {
                const items = v.filter(Boolean).map((item) =>
                  typeof item === "string" ? item : item?.window || item?.deadline || item?.label || JSON.stringify(item)
                );
                return `${k}: ${items.length ? items.join(" ") : "None specified"}`;
              }
              return `${k}: ${v?.window || v?.deadline || v?.label || JSON.stringify(v)}`;
            });
        resultEl.appendChild(
          buildSection(
            "⏱️ Reporting Deadlines:",
            "rgba(245, 158, 11, 0.08)",
            "#f59e0b",
            deadlineItems,
            "Report immediately to your bank and 1930."
          )
        );
      }

      const checklist = payload.evidence_checklist;
      const checklistItems = Array.isArray(checklist?.items)
        ? checklist.items
        : Array.isArray(checklist)
          ? checklist
          : [];

      if (checklistItems.length) {
        const checklistLabels = checklistItems.map((item) => {
          if (typeof item === "string") return item;
          const base = item?.label || item?.item || JSON.stringify(item);
          return item?.required ? `${base} (Required)` : base;
        });
        resultEl.appendChild(
          buildSection(
            "📋 Evidence Checklist:",
            "rgba(34, 197, 94, 0.08)",
            "#22c55e",
            checklistLabels,
            checklist?.description || "Save screenshots, SMS alerts, and transaction IDs."
          )
        );
      }
      const formatRbiValue = (val, fallback) => {
        if (val == null || val === "") return fallback;
        if (typeof val === "string" || typeof val === "number" || typeof val === "boolean") {
          return String(val);
        }
        if (Array.isArray(val)) {
          const parts = val.map((v) => formatRbiValue(v, "")).filter(Boolean);
          return parts.length ? parts.join("; ") : fallback;
        }
        if (typeof val === "object") {
          const parts = Object.entries(val)
            .map(([k, v]) => {
              const formatted = formatRbiValue(v, "");
              return formatted ? `${k}: ${formatted}` : "";
            })
            .filter(Boolean);
          return parts.length ? parts.join(" | ") : fallback;
        }
        return fallback;
      };

      const rbi = guidance?.rbi_guidance;
      if (rbi && typeof rbi === "object") {
        const conditionsText = formatRbiValue(rbi.conditions, "None specified");

        const rbiLines = [
          `Regime: ${formatRbiValue(rbi.regime, "Not specified")}`,
          `Message: ${formatRbiValue(rbi.message, "No additional RBI guidance note provided.")}`,
          `Applicable direction: ${formatRbiValue(rbi.applicable_direction, "Pending official RBI Direction / bank review")}`,
          `Conditions: ${conditionsText}`,
          `Compensation: ${formatRbiValue(rbi.compensation, "Subject to bank & RBI assessment (not guaranteed)")}`,
        ];

        resultEl.appendChild(
          buildSection(
            "🏦 RBI Guidance (Non-Binding Summary):",
            "rgba(148, 163, 184, 0.12)",
            "#94a3b8",
            rbiLines,
            guidance?.warning || "Subject to bank and RBI verification; refund or compensation is not guaranteed."
          )
        );
      }
    } catch (err) {
      resultEl.textContent =
        err?.message || "Failed to generate emergency plan.";
    } finally {
      btn.disabled = false;
    }
  });
}

function initLetterGenerator() {
  const previewEl = document.getElementById("letter-preview");
  const statusEl = document.getElementById("letter-status");
  const previewBtn = document.getElementById("generate-letter-btn");
  const downloadBtn = document.getElementById("download-letter-btn");
  if (!previewEl || !statusEl) return;

  function showStatus(msg) {
    statusEl.removeAttribute("hidden");
    statusEl.textContent = msg;
  }

  function extractLetterText(res) {
    return (
      res?.data?.letter_text ||
      res?.letter_text ||
      res?.letter ||
      res?.content ||
      res?.text ||
      ""
    );
  }

  function getPreviewText() {
    return "value" in previewEl
      ? previewEl.value
      : previewEl.textContent;
  }

  function setPreviewText(text) {
    if ("value" in previewEl) {
      previewEl.value = text;
    } else {
      previewEl.textContent = text;
    }
    previewEl.style.display = "block";
  }

  if (previewBtn) {
    previewBtn.addEventListener("click", async () => {
      if (!validateEmergencyPlanForm()) {
     return;
      }
      showStatus("Generating letter preview...");
      previewBtn.disabled = true;

      try {
        const res = await postJsonRaw(
          "/api/generate-letter",
          getLetterPayload()
        );
        const letterText = extractLetterText(res) || JSON.stringify(res, null, 2);
        setPreviewText(letterText);
        showStatus("Letter preview ready. You can edit it above before downloading.");
      } catch (err) {
        showStatus(err?.message || "Failed to generate letter preview.");
      } finally {
        previewBtn.disabled = false;
      }
    });
  }

  if (downloadBtn) {
    downloadBtn.addEventListener("click", async () => {
      if (!validateLetterForm()) {
     return;
     }
      showStatus("Preparing PDF download...");
      downloadBtn.disabled = true;

      try {
        let letterText = getPreviewText().trim();
        if (!letterText) {
          const genRes = await postJsonRaw(
            "/api/generate-letter",
            getLetterPayload()
          );
          letterText = extractLetterText(genRes);
          if (letterText) {
            setPreviewText(letterText);
          }
        }

        const response = await fetch("/api/download-letter", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ letter_text: letterText }),
        });

        if (!response.ok) {
          let errMsg = `PDF download failed (HTTP ${response.status}).`;
          try {
            const errData = await response.json();
            errMsg = errData?.error || errData?.message || errMsg;
          } catch {
            // Keep default message
          }
          throw new Error(errMsg);
        }

        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "fraud-complaint-letter.pdf";
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => {
          URL.revokeObjectURL(url);
        }, 60000);
        showStatus("PDF downloaded successfully.");
      } catch (err) {
        showStatus(err?.message || "Failed to download PDF.");
      } finally {
        downloadBtn.disabled = false;
      }
    });
  }
}

function initGoldenHourUI() {
  initResponseTracker();
  initEmergencyToggle();
  initEmergencyPlanForm();
  initLetterGenerator();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initGoldenHourUI);
} else {
  initGoldenHourUI();
}
