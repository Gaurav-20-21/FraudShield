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
  "upi"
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
  "@"
];

function setBadgeState(label, levelClass) {
  riskBadge.className = "badge";
  if (levelClass) {
    riskBadge.classList.add(levelClass);
  }
  riskBadge.textContent = label;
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
    let endpoint = "/api/check-message";
    let payload = { message: rawMsg };

    if (rawUrl) {
      endpoint = "/api/check-url";
      payload = { url: rawUrl };
    }

    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    const data = await response.json();

    const level = (data.level || "Medium").toLowerCase();
    if (level.includes("high")) {
      setBadgeState(`High Risk (${data.score ?? "?"}/100)`, "badge-high");
    } else if (level.includes("low")) {
      setBadgeState(`Low Risk (${data.score ?? "?"}/100)`, "badge-low");
    } else {
      setBadgeState(`Medium Risk (${data.score ?? "?"}/100)`, "badge-medium");
    }

    const reasons = (data.reasons || []).join(", ");
    const steps = (data.next_steps || []).join(" | ");
    resultText.textContent = `Reasons: ${reasons || "None"} — Next steps: ${steps || "Stay cautious"}`;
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