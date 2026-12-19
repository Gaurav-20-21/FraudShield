const urlInput = document.getElementById("url-input");
const msgInput = document.getElementById("msg-input");
const checkBtn = document.getElementById("check-btn");
const clearBtn = document.getElementById("clear-btn");
const riskBadge = document.getElementById("risk-badge");
const resultText = document.getElementById("result-text");

const redFlagWords = [
  "kyc",
  "urgent",
  "suspended",
  "blocked",
  "otp",
  "pin",
  "lottery",
  "prize",
  "part-time",
  "work from home",
  "click here",
  "verify now",
  "bank account",
  "upi",
];

const riskyUrlParts = [
  "http://",
  "bit.ly",
  "tinyurl",
  "t.me",
  "free-",
  "-verify",
  "-update",
  "-kyc",
  "@",
];

function setBadgeState(label, levelClass) {
  riskBadge.className = "badge";
  if (levelClass) {
    riskBadge.classList.add(levelClass);
  }
  riskBadge.textContent = label;
}

function normalizeUrlForMatch(rawUrl) {
  const trimmed = rawUrl.trim();
  const withScheme = /^https?:\/\//i.test(trimmed)
    ? trimmed
    : `https://${trimmed}`;

  try {
    const parsed = new URL(withScheme);
    const username = decodeURIComponent(parsed.username || "");
    const password = decodeURIComponent(parsed.password || "");
    const authPart = username || password ? `${username}:${password}@` : "";

    const host = parsed.hostname.toLowerCase().replace(/^www\./, "");
    const portPart = parsed.port ? `:${parsed.port}` : "";
    const path = parsed.pathname.replace(/\/+$/, "");
    const queryPart = parsed.search || "";
    const hashPart = parsed.hash || "";

    return `${authPart}${host}${portPart}${path}${queryPart}${hashPart}`;
  } catch {
    return trimmed.replace(/^https?:\/\//i, "").replace(/\/+$/, "");
  }
}

function stripDuplicateUrl(rawMsg, rawUrl) {
  if (!rawMsg || !rawUrl) {
    return rawMsg;
  }

  // 1. Exact match removal
  let cleaned = rawMsg.split(rawUrl).join(" ");

  // 2. Minor-formatting match removal (protocol, www., trailing slash)
  const normalizedTarget = normalizeUrlForMatch(rawUrl);
  const urlLikeTokens = cleaned.match(/(?:https?:\/\/|www\.)?\S+/gi) || [];

  for (const token of urlLikeTokens) {
    const tokenClean = token.replace(/[),.;!?]+$/, "");
    if (normalizeUrlForMatch(tokenClean) === normalizedTarget) {
      cleaned = cleaned.split(token).join(" ");
    }
  }

  return cleaned.replace(/\s+/g, " ").trim();
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(`Request failed (${response.status})`);
  }

  return response.json();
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

async function analyzeInputs() {
  const rawUrl = urlInput.value.trim();
  const rawMsg = msgInput.value.trim();

  if (!rawUrl && !rawMsg) {
    setBadgeState("No Input Provided", "badge-medium");
    resultText.textContent = "Please paste a link or suspicious message first.";
    return;
  }

  setBadgeState("Checking...", "badge-medium");
  resultText.textContent = "Talking to FraudShield backend...";

  try {
    const requests = [];
    const messageToCheck = stripDuplicateUrl(rawMsg, rawUrl);

    if (messageToCheck) {
      requests.push(postJson("/api/check-message", { message: messageToCheck }));
    }

    if (rawUrl) {
      requests.push(postJson("/api/check-url", { url: rawUrl }));
    }

    if (requests.length === 0) {
      setBadgeState("No Input Provided", "badge-medium");
      resultText.textContent = "Please paste a link or suspicious message first.";
      return;
    }

    const results = await Promise.all(requests);

    const combinedScore = Math.min(
      100,
      results.reduce((sum, item) => sum + (Number(item.score) || 0), 0)
    );

    const uniqueList = (arr) => [
      ...new Set(
        arr
          .map((s) => (typeof s === "string" ? s.trim() : s))
          .filter(Boolean)
      ),
    ];

    const reasons = uniqueList(results.flatMap((item) => item.reasons || []));
    const next_steps = uniqueList(
      results.flatMap((item) => item.next_steps || item.nextSteps || [])
    );

    let levelText = "Low";
    if (combinedScore >= 60) {
      levelText = "High";
    } else if (combinedScore >= 30) {
      levelText = "Medium";
    }

    const data =
      results.length === 1
        ? {
            ...results[0],
            score: Number(results[0].score) || 0,
            level: results[0].level || levelText,
            reasons: uniqueList(results[0].reasons || []),
            next_steps: uniqueList(
              results[0].next_steps || results[0].nextSteps || []
            ),
          }
        : {
            ...results[0],
            score: combinedScore,
            level: levelText,
            reasons,
            next_steps,
          };

    const level = String(data.level || "Medium").toLowerCase();
    if (level.includes("high")) {
      setBadgeState(`High Risk (${data.score ?? "?"}/100)`, "badge-high");
    } else if (level.includes("low")) {
      setBadgeState(`Low Risk (${data.score ?? "?"}/100)`, "badge-low");
    } else {
      setBadgeState(`Medium Risk (${data.score ?? "?"}/100)`, "badge-medium");
    }

    const score = Number(data.score ?? 0);
    const barColor = level.includes("high")
      ? "#ef4444"
      : level.includes("low")
      ? "#22c55e"
      : "#f59e0b";

    resultText.textContent = "";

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
    scoreValue.textContent = `${score}/100`;

    scoreHeader.append(scoreLabel, scoreValue);

    const barTrack = document.createElement("div");
    barTrack.style.cssText =
      "width: 100%; height: 10px; background: #1e293b; border-radius: 999px; overflow: hidden;";

    const barFill = document.createElement("div");
    const clampedScore = Math.min(Math.max(score, 0), 100);
    barFill.style.cssText = `width: ${clampedScore}%; height: 100%; background: ${barColor}; border-radius: 999px;`;

    barTrack.appendChild(barFill);
    scoreCard.append(scoreHeader, barTrack);

    const reasonsBox = buildSection(
      "⚠️ Why it was flagged:",
      "rgba(239, 68, 68, 0.08)",
      "#ef4444",
      data.reasons,
      "No specific red flags reported."
    );

    const stepsBox = buildSection(
      "✅ What you should do next:",
      "rgba(34, 197, 94, 0.08)",
      "#22c55e",
      data.next_steps,
      "Stay cautious and verify before clicking."
    );

    resultText.append(scoreCard, reasonsBox, stepsBox);
  } catch (err) {
    setBadgeState("Connection Error", "badge-high");
    resultText.textContent = "Could not reach backend. Make sure app.py is running.";
  }

  document.getElementById("result").scrollIntoView({ behavior: "smooth" });
}

function clearInputs() {
  urlInput.value = "";
  msgInput.value = "";
  setBadgeState("Awaiting Input", "");
  resultText.textContent = "Run a check above to see detected red flags and next steps.";
  urlInput.focus();
}

checkBtn.addEventListener("click", analyzeInputs);
clearBtn.addEventListener("click", clearInputs);