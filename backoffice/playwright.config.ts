import { defineConfig } from "@playwright/test";

// A port of its own: a back office already running is neither taken for this
// one nor in its way.
const PORT = 8083;

/**
 * Every page of the back office in a real Chromium, as it is deployed: the
 * built page, served by the operator's own server with the headers it sends, so
 * a page that its content policy breaks fails here. What the API answers comes
 * from `e2e/days.ts`, so no database is ever asked.
 */
export default defineConfig({
	testDir: "./e2e",
	timeout: 60_000,
	expect: { timeout: 10_000 },
	retries: 0,
	fullyParallel: true,
	forbidOnly: Boolean(process.env.CI),
	use: { baseURL: `http://localhost:${PORT}` },
	webServer: {
		command: `pnpm build && cd ../api && uv run uvicorn --app-dir src operator_server:app --host localhost --port ${PORT} --no-proxy-headers`,
		env: {
			// Not the settings of whoever runs this.
			BEATS_OPERATOR_ENV_FILE: ".env.operator.does-not-exist",
			BACKOFFICE_DEV_OPERATOR: "e2e",
			OPERATOR_ALLOWLIST: JSON.stringify([
				{ sub: "e2e", email: "me@example.com", role: "operator" },
			]),
			OPERATOR_DB_DSN: "mongodb://localhost:1",
		},
		url: `http://localhost:${PORT}`,
		reuseExistingServer: false,
		timeout: 120_000,
	},
});
