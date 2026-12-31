const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const scriptPath = path.resolve(__dirname, "../static/script.js");
const src = fs.readFileSync(scriptPath, "utf8");
const match = src.match(/function normalizeUrlForMatch\(rawUrl\)\s*\{[\s\S]*?\n\}/);
assert.ok(match, "normalizeUrlForMatch not found in static/script.js");

const normalizeUrlForMatch = new Function(`${match[0]}; return normalizeUrlForMatch;`)();

// Normal URL path
assert.equal(
  normalizeUrlForMatch("https://alice:secret123@Example.COM:8443/login/?a=1#top"),
  "https://example.com:8443/login?a=1#top"
);
assert.equal(
  normalizeUrlForMatch("http://admin@example.com/path/"),
  "http://example.com/path"
);

// Fallback path
const fallbackOut = normalizeUrlForMatch("alice:secret@[invalid-host]/path/");
assert.ok(!fallbackOut.includes("alice") && !fallbackOut.includes("secret"));

console.log("PASS: normalizeUrlForMatch credential tests");
