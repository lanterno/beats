import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { type BrowserContext, type BrowserContextOptions, chromium } from "@playwright/test";

/** A Chromium of its own with the extension in `build` loaded, and nothing else. */
export async function launch(build: string, options: BrowserContextOptions = {}) {
	const profile = await mkdtemp(join(tmpdir(), "extension-"));
	const path = resolve(import.meta.dirname, "..", build);
	const context: BrowserContext = await chromium.launchPersistentContext(profile, {
		// The full browser: the headless shell runs no extensions. CHROMIUM_PATH
		// names one already on the machine instead of Playwright's download.
		...(process.env.CHROMIUM_PATH
			? { executablePath: process.env.CHROMIUM_PATH }
			: { channel: "chromium" }),
		args: [`--disable-extensions-except=${path}`, `--load-extension=${path}`],
		viewport: { width: 760, height: 560 },
		locale: "en-GB",
		...options,
	});
	const background = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
	return {
		context,
		background,
		page: (name: "popup" | "options") => new URL(`/${name}.html`, background.url()).href,
		async close() {
			await context.close();
			await rm(profile, { recursive: true, force: true });
		},
	};
}
