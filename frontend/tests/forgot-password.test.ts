import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

console.log("=== RUNNING FORGOT-PASSWORD INTEGRITY & SECURITY TESTS ===");

const pagePath = path.resolve(__dirname, "../src/app/(auth)/forgot-password/page.tsx");
const authRouterPath = path.resolve(__dirname, "../../backend/app/api/v1/auth.py");
const authServicePath = path.resolve(__dirname, "../../backend/app/services/auth.py");

let assertionsPassed = 0;

// 1. Verify filesystem existence of the honest forgot-password page
assert.ok(fs.existsSync(pagePath), "forgot-password page.tsx does not exist on disk");
assertionsPassed++;
console.log(`[PASS] Page file exists at: ${pagePath}`);

const pageContent = fs.readFileSync(pagePath, "utf-8");

// 2. Verify no deceptive/fake submit forms that simulate false reset success
assert.ok(!pageContent.includes("<form"), "Page should not render a fake form that simulates non-existent reset success");
assert.ok(!pageContent.includes("alert("), "Page should not use fake client-side alert dialogs");
assertionsPassed += 2;
console.log("[PASS] Verified zero deceptive forms or fake success simulation");

// 3. Verify transparent administrative assistance messaging and official support channels
assert.ok(
  pageContent.includes("Self-Service Reset Unavailable"),
  "Page must display honest disclosure that self-service reset is unavailable"
);
assert.ok(
  pageContent.includes("support@medinexus.health"),
  "Page must provide official administrative support contact"
);
assert.ok(
  pageContent.includes('href="/login"'),
  "Page must provide secure return navigation to sign in"
);
assertionsPassed += 3;
console.log("[PASS] Verified honest administrative guidance, support email, and login return navigation");

// 4. Verify Backend API status: confirm zero insecure/unauthenticated reset endpoints
assert.ok(fs.existsSync(authRouterPath), "Backend auth.py router does not exist");
const authRouterContent = fs.readFileSync(authRouterPath, "utf-8");
assert.ok(
  !authRouterContent.includes("password_reset"),
  "Backend router should not have unimplemented password_reset stubs"
);
assert.ok(
  !authRouterContent.includes("forgot_password"),
  "Backend router should not have unimplemented forgot_password stubs"
);
assertionsPassed += 3;
console.log("[PASS] Verified backend auth router contains zero broken or partial reset stubs");

// 5. Verify Backend AuthService: confirm no insecure token issuance
assert.ok(fs.existsSync(authServicePath), "Backend auth.py service does not exist");
const authServiceContent = fs.readFileSync(authServicePath, "utf-8");
assert.ok(
  !authServiceContent.includes("def reset_password"),
  "AuthService should not contain unverified reset methods without DB schema backing"
);
assertionsPassed += 2;
console.log("[PASS] Verified backend AuthService contains zero mock or insecure reset methods");

console.log(`\nAll ${assertionsPassed} forgot-password integrity assertions passed successfully!`);
