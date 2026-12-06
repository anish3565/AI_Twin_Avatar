// Writes js/config.js from the API_BASE environment variable.
// Vercel build command for the frontend project: node write-config.js
// The generated file is not committed (see .gitignore), so the backend address never appears in the repo.
const fs = require("fs");
const path = require("path");

const apiBase = (process.env.API_BASE || "").trim().replace(/\/+$/, "");
if (!/^https?:\/\/[^\s"']+$/.test(apiBase)) {
  console.error("API_BASE must be set to the backend URL, for example https://your-backend.example.com");
  process.exit(1);
}

const target = path.join(__dirname, "js", "config.js");
fs.writeFileSync(target, `window.API_BASE = ${JSON.stringify(apiBase)};\n`);
console.log("Wrote " + target);
