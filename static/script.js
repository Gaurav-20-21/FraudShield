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
    const username = decodeURIComponent(parsed.username || "");
    const password = decodeURIComponent(parsed.password || "");
    const authPart = username || password ? `${username}:${password}@` : "";

    const host = parsed.hostname.toLowerCase();
    const portPart = parsed.port ? `:${parsed.port}` : "";
    const path = parsed.pathname.replace(/\/+$/, "");
    const queryPart = parsed.search || "";
    const hashPart = parsed.hash || "";

    return `${protocol}//${authPart}${host}${portPart}${path}${queryPart}${hashPart}`;
  } catch {
    return trimmed.replace(/\/+$/, "");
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

  function updateProgress() {
    const checkedCount = checkboxes.filter((cb) => cb.checked).length;
    if (progressEl) {
      progressEl.textContent = `${checkedCount} of ${checkboxes.length} steps completed`;
    }
  }

  const saved = readState();
  checkboxes.forEach((cb) => {
    cb.checked = Boolean(saved[cb.dataset.step]);
    cb.addEventListener("change", () => {
      const next = readState();
      next[cb.dataset.step] = cb.checked;
      writeState(next);
      updateProgress();
    });
  });

  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      checkboxes.forEach((cb) => {
        cb.checked = false;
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

function initGoldenHourUI() {
  initResponseTracker();
  initEmergencyToggle();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initGoldenHourUI);
} else {
  initGoldenHourUI();
}