/**
 * Runs all standalone frontend TypeScript integration tests (`frontend/tests/*.test.ts`)
 * using the locked `jiti` TypeScript runtime with `@/*` path resolution.
 */
const fs = require("fs");
const path = require("path");

const frontendDir = path.resolve(__dirname, "..");
const createJiti = require(path.resolve(frontendDir, "node_modules/jiti"));
const jiti = createJiti(__filename, {
  alias: {
    "@": path.resolve(frontendDir, "src"),
  },
});

async function main() {
  const testDir = path.resolve(frontendDir, "tests");
  const files = fs
    .readdirSync(testDir)
    .filter((file) => file.endsWith(".test.ts"))
    .sort();

  let passed = 0;
  let failed = 0;

  for (const file of files) {
    try {
      const mod = await jiti(path.join(testDir, file));
      if (mod && typeof mod.default === "function") {
        await mod.default();
      }
      passed += 1;
    } catch (error) {
      failed += 1;
      console.error(`FAIL: ${file}`, error && error.stack ? error.stack : error);
    }
  }

  console.log(`FRONTEND_TEST_SUMMARY: ${passed}/${files.length} passed, ${failed} failed`);
  process.exit(failed > 0 ? 1 : 0);
}

main();
