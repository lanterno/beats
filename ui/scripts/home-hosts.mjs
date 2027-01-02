/**
 * Opens the live home page as somebody new does, reads it to its end, and fails when it
 * asks a host that is not on the list below, when the page does not draw, or when its content
 * policy (scripts/content-policy.ts) stops something it asked for. Then the pages
 * beside it, which ask nobody but lifepete.com and load no script. PRIVACY.md
 * (The website) says whom the page talks to, so a host is added there first.
 *
 *   node scripts/home-hosts.mjs
 *
 * The browser asks not to be tracked, so the visitor counter must stay away, and a look a
 * day is not counted as a visitor. CHROMIUM_PATH names a browser if Playwright's own is
 * not installed.
 */
import { chromium } from "@playwright/test";

const HOME = "https://lifepete.com/";
const HOSTS = [
	"lifepete.com",
	// The status file (docs/status-page.md).
	"storage.googleapis.com",
];

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
try {
	const context = await browser.newContext({
		viewport: { width: 390, height: 844 },
		extraHTTPHeaders: { "Sec-GPC": "1" },
	});
	await context.addInitScript(() => {
		Object.defineProperty(navigator, "globalPrivacyControl", { value: true });
	});
	const asked = new Set();
	const stopped = [];
	context.on("request", (request) => {
		const url = new URL(request.url());
		if (url.protocol.startsWith("http")) asked.add(url.hostname);
	});

	const page = await context.newPage();
	page.on("console", (message) => {
		if (message.type() === "error" && message.text().includes("Content Security Policy"))
			stopped.push(message.text());
	});
	await page.goto(HOME);
	await page.getByRole("heading", { level: 1 }).waitFor();
	// The footer's link is the last thing drawn, and only this site has it.
	await page.getByRole("link", { name: "Imprint" }).scrollIntoViewIfNeeded();
	await page.waitForLoadState("networkidle");

	const strangers = [...asked].filter((host) => !HOSTS.includes(host));
	console.log(`asked: ${[...asked].join(", ")}`);
	if (strangers.length > 0) {
		console.error(`not on the list: ${strangers.join(", ")}`);
		process.exitCode = 1;
	}

	if (stopped.length > 0) {
		console.error(`stopped by the page's policy:\n${stopped.join("\n")}`);
		process.exitCode = 1;
	}

	// The service worker is there by now, and must not answer these with the app.
	for (const name of ["hobbies", "overtime", "freelance", "teams"]) {
		asked.clear();
		await page.goto(`${HOME}${name}.html`);
		await page.getByRole("link", { name: "Imprint" }).scrollIntoViewIfNeeded();
		await page.waitForLoadState("networkidle");
		const scripts = await page.locator("script[src]").count();
		console.log(`${name}.html asked: ${[...asked].join(", ")}`);
		if ([...asked].join() !== "lifepete.com" || scripts > 0) {
			console.error(`${name}.html asks another site or loads a script (${scripts})`);
			process.exitCode = 1;
		}
	}
} finally {
	await browser.close();
}
