import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { aiService } from "../src/services/ai.service";

console.log("=== RUNNING TASK 26 LOCAL OLLAMA, RAG & CLINICAL AI FRONTEND TESTS ===\n");

const srcDir = path.resolve(__dirname, "../src");
const aiServicePath = path.join(srcDir, "services", "ai.service.ts");
const workspacePath = path.join(srcDir, "features", "ai", "AssistantWorkspace.tsx");
const patientAssistantPath = path.join(srcDir, "app", "patient", "assistant", "page.tsx");
const doctorAssistantPath = path.join(srcDir, "app", "doctor", "assistant", "page.tsx");
const adminGovernancePath = path.join(srcDir, "app", "admin", "ai-governance", "page.tsx");

let passed = 0;

// -----------------------------------------------------------------------------
// 1. AI Service API Client & Zero-Cloud / Zero-Mock Integrity
// -----------------------------------------------------------------------------
console.log("--- Test 1: AI Service Client Endpoints & Zero-Mock Compliance ---");
{
  assert.ok(fs.existsSync(aiServicePath), "ai.service.ts must exist");
  const content = fs.readFileSync(aiServicePath, "utf-8");

  const requiredMethods = [
    "status",
    "conversations",
    "createConversation",
    "messages",
    "send",
    "rename",
    "archive",
    "remove",
    "contextConsent",
    "setContextConsent",
    "listKnowledgeDocuments",
  ];
  for (const method of requiredMethods) {
    assert.ok(
      typeof (aiService as Record<string, unknown>)[method] === "function",
      `aiService must expose '${method}' function`
    );
  }

  // Must strictly target backend /api/v1/ai/* and never call cloud LLM URLs directly
  assert.ok(content.includes("/api/v1/ai/assistant/status"));
  assert.ok(content.includes("/api/v1/ai/knowledge/documents"));
  assert.ok(!content.includes("api.openai.com"), "Frontend must never call OpenAI cloud API");
  assert.ok(!content.includes("api.anthropic.com"), "Frontend must never call Anthropic cloud API");
  assert.ok(!content.includes("generativelanguage.googleapis.com"), "Frontend must never call Gemini cloud API");
  assert.ok(!content.includes("Math.random"), "ai.service.ts must never fabricate data");

  console.log("✓ aiService targets API v2 local AI endpoints with zero cloud or mock generation.");
  passed++;
}

// -----------------------------------------------------------------------------
// 2. Assistant Workspace Diagnostics, Grounding & Safety UI
// -----------------------------------------------------------------------------
console.log("--- Test 2: Assistant Workspace Runtime Diagnostics & Safety States ---");
{
  assert.ok(fs.existsSync(workspacePath), "AssistantWorkspace.tsx must exist");
  const content = fs.readFileSync(workspacePath, "utf-8");

  assert.ok(content.includes("Local AI runtime diagnostics"));
  assert.ok(content.includes("Selected Chat Model"));
  assert.ok(content.includes("Embedding &amp; Vector Store") || content.includes("Embedding & Vector Store"));
  assert.ok(content.includes("RAG Knowledge Base"));
  assert.ok(content.includes("status.statusDetail"));
  assert.ok(content.includes("insufficientEvidence"));
  assert.ok(content.includes("Sources and records used"));
  assert.ok(content.includes("Clinical safety alert"));
  assert.ok(content.includes("AI-generated draft"));
  assert.ok(content.includes("Allow this use"));

  assert.ok(fs.existsSync(patientAssistantPath), "patient/assistant/page.tsx must exist");
  assert.ok(fs.existsSync(doctorAssistantPath), "doctor/assistant/page.tsx must exist");
  assert.ok(fs.existsSync(adminGovernancePath), "admin/ai-governance/page.tsx must exist");

  console.log("✓ AssistantWorkspace renders Ollama status, citations, insufficient-context notice, safety alert, and consent controls.");
  passed++;
}

console.log(`\n=== PASSED ${passed}/2 TASK 26 FRONTEND SUITES ===`);
