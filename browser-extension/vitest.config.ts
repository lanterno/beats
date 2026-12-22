import { defineConfig } from "vitest/config";

export default defineConfig({
	define: {
		__API_URL__: JSON.stringify("https://api.test"),
		__WEB_URL__: JSON.stringify("https://web.test"),
		__TARGET__: JSON.stringify("chrome"),
	},
	test: {
		include: ["src/**/*.test.ts"],
		environment: "node",
		// Local days are the point of half of these, so the zone is fixed to one
		// that changes its clocks.
		env: { TZ: "Europe/Berlin" },
	},
});
