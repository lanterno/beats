import { defineConfig } from "@playwright/test";

/**
 * The built extension in a real Chromium (`pnpm build` first). `local.spec.ts`
 * needs nothing else and runs in CI; `account.spec.ts` needs a real API and
 * skips itself without one.
 */
export default defineConfig({
	testDir: "./e2e",
	timeout: 30_000,
	retries: 0,
	// Each test starts a browser of its own, with the extension in it.
	workers: 2,
});
