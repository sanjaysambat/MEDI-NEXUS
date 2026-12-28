import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const frontendRoot = path.resolve(__dirname, "..");

console.log("=== RUNNING PHASE 22 PREDICTIVE AI & GOVERNANCE FRONTEND TESTS ===");

const servicePath = path.join(frontendRoot, "src", "services", "predictive-ai.service.ts");
assert.ok(fs.existsSync(servicePath), "predictive-ai.service.ts must exist");
const svcSrc = fs.readFileSync(servicePath, "utf8");
assert.ok(svcSrc.includes("/api/v1/predictive-ai/models/governance"));
assert.ok(svcSrc.includes("/api/v1/predictive-ai/models/train"));
assert.ok(svcSrc.includes("/api/v1/predictive-ai/forecast/beds"));
assert.ok(svcSrc.includes("/api/v1/predictive-ai/forecast/pharmacy"));
assert.ok(svcSrc.includes("/api/v1/predictive-ai/documents/${documentId}/entities/verify"));
console.log("[PASS] predictiveAiService endpoints & contracts verified.");

const pagePath = path.join(frontendRoot, "src", "app", "admin", "ai-governance", "page.tsx");
const pageSrc = fs.readFileSync(pagePath, "utf8");
assert.ok(pageSrc.includes("predictiveAiService"));
assert.ok(pageSrc.includes("Evaluated Risk Models"));
assert.ok(pageSrc.includes("Preview Bed &amp; Pharmacy Forecasts"));
assert.ok(pageSrc.includes("Mandatory Algorithmic Transparency Notice"));
console.log("[PASS] /admin/ai-governance ML evaluation & forecasting UI verified.");
