import { defineConfig } from "@playwright/test";

const STORAGE_STATE = "e2e/.auth/state.json";

export default defineConfig({
	testDir: "./e2e",
	timeout: 30_000,
	retries: 0,
	use: {
		baseURL: "http://localhost:8080",
		headless: true,
	},
	projects: [
		// Mints a session first; every spec then starts signed in. Without it the
		// pages behind ProtectedRoute redirect to the homepage and the suite
		// tests an empty screen.
		{ name: "setup", testMatch: /\.setup\.ts$/ },
		{
			name: "chromium",
			use: { browserName: "chromium", storageState: STORAGE_STATE },
			dependencies: ["setup"],
			testIgnore: /\.setup\.ts$/,
		},
	],
	webServer: {
		command: "pnpm dev",
		// Else there is no /status to look at. No such file is there but for the spec that answers.
		env: { VITE_STATUS_URL: "http://localhost:8080/made-up-status.json" },
		url: "http://localhost:8080",
		reuseExistingServer: true,
		timeout: 15_000,
	},
});
