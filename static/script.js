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
    const requests = [];
    if (rawMsg) {
      requests.push(
        fetch("/api/check-message", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: rawMsg }),
        }).then((r) => r.json())
      );
    }
    if (rawUrl) {
      requests.push(
        fetch("/api/check-url", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: rawUrl }),
        }).then((r) => r.json())
      );
    }

    const results = await Promise.all(requests);

    const combinedScore = Math.min(
      100,
      results.reduce((sum, item) => sum + (Number(item.score) || 0), 0)
    );

    const uniqueList = (arr) => [
      ...new Set(arr.map((s) => (typeof s === "string" ? s.trim() : s)).filter(Boolean)),
    ];

    const reasons = uniqueList(results.flatMap((item) => item.reasons || []));
    const next_steps = uniqueList(
      results.flatMap((item) => item.next_steps || item.nextSteps || [])
    );

    let levelText = "Low";
    if (combinedScore >= 70) {
      levelText = "High";
    } else if (combinedScore >= 40) {
      levelText = "Medium";
    }

    const data =
      results.length === 1
        ? results[0]
        : {
            ...results[0],
            score: combinedScore,
            level: levelText,
            reasons,
            next_steps,
          };

    const level = (data.level || "Medium").toLowerCase();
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

 const reasonsHtml = (data.reasons && data.reasons.length)
   ? data.reasons.map(r => `<li>${r}</li>`).join("")
   : "<li>No specific red flags reported.</li>";

 const stepsHtml = (data.next_steps && data.next_steps.length)
   ? data.next_steps.map(s => `<li>${s}</li>`).join("")
   : "<li>Stay cautious and verify before clicking.</li>";

 resultText.innerHTML = `
      <div style="margin: 14px 0 18px 0; padding: 12px; background: rgba(15, 23, 42, 0.6); border-radius: 10px; border: 1px solid #334155;">
        <div style="display:flex; justify-content:space-between; font-size:14px; margin-bottom:8px;">
          <span style="color:#cbd5e1;">Risk Score</span>
          <strong style="color:${barColor}; font-size:15px;">${score}/100</strong>
        </div>
        <div style="width:100%; height:10px; background:#1e293b; border-radius:999px; overflow:hidden;">
          <div style="width:${Math.min(Math.max(score, 0), 100)}%; height:100%; background:${barColor}; border-radius:999px; transition: width 0.5s ease;"></div>
        </div>

      </div>

      <div style="padding: 12px 14px; margin-bottom: 12px; background: rgba(239, 68, 68, 0.08); border-left: 4px solid ${barColor}; border-radius: 6px;">
        <strong style="display:block; margin-bottom:6px; color:#f8fafc;">⚠️ Why it was flagged:</strong>
        <ul style="margin:0 0 0 18px; padding:0; color:#e2e8f0; line-height:1.6;">${reasonsHtml}</ul>
      </div>

      <div style="padding: 12px 14px; background: rgba(34, 197, 94, 0.08); border-left: 4px solid #22c55e; border-radius: 6px;">
        <strong style="display:block; margin-bottom:6px; color:#f8fafc;">✅ What you should do next:</strong>
        <ul style="margin:0 0 0 18px; padding:0; color:#e2e8f0; line-height:1.6;">${stepsHtml}</ul>
      </div>
    `;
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