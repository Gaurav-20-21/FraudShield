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

function analyzeInputs() {
  const rawUrl = urlInput.value.trim();
  const rawMsg = msgInput.value.trim();

  if (!rawUrl && !rawMsg) {
    setBadgeState("No Input Provided", "badge-medium");
    resultText.textContent = "Please paste a link or suspicious message above before clicking Check Now.";
    return;
  }

  const combined = `${rawUrl} ${rawMsg}`.toLowerCase();
  const foundFlags = [];

  for (const word of redFlagWords) {
    if (combined.includes(word)) {
      foundFlags.push(`Keyword: "${word}"`);
    }
  }

  const lowerUrl = rawUrl.toLowerCase();
  if (lowerUrl) {
    for (const part of riskyUrlParts) {
      if (lowerUrl.includes(part)) {
        foundFlags.push(`Link pattern: "${part}"`);
      }
    }
    const slashCount = (lowerUrl.match(/\//g) || []).length;
    if (slashCount >= 4) {
      foundFlags.push("Long or multi-path URL structure");
    }
  }

  if (foundFlags.length >= 3) {
    setBadgeState("High Risk — Likely Scam", "badge-high");
    resultText.textContent = `Detected ${foundFlags.length} red flags (${foundFlags.slice(0, 4).join(", ")}). Do not click links, share OTPs/PINs, or send money.`;
  } else if (foundFlags.length >= 1) {
    setBadgeState("Medium Risk — Be Cautious", "badge-medium");
    resultText.textContent = `Spotted ${foundFlags.length} potential warning sign (${foundFlags.slice(0, 4).join(", ")}). Verify the sender through an official app or website first.`;
  } else {
    setBadgeState("Low Risk (Basic Check)", "badge-low");
    resultText.textContent = "No common scam keywords or obvious link patterns were spotted in this quick check. Still stay careful with unexpected requests.";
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