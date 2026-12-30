/**
 * How long the live home page takes to show its first screen on a slow phone: the largest
 * thing on it drawn, the middle one of three visits, each with nothing stored. It prints the
 * figure and fails above the limit.
 *
 *   node scripts/home-speed.mjs [address]
 *
 * The phone and its connection are those Lighthouse makes up, so the figure can be set beside
 * one from there. The limit is where a page counts as slow (web.dev/lcp), and not a target:
 * what to watch is the figure from one day to the next. The browser asks not to be tracked,
 * so a look a day is not counted as a visitor. CHROMIUM_PATH names a browser if Playwright's
 * own is not installed.
 */
import { chromium } from "@playwright/test";

const HOME = process.argv[2] ?? "https://lifepete.com/";
const LIMIT = 4000;
const VISITS = 3;

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });

async function visit() {
	const context = await browser.newContext({
		viewport: { width: 390, height: 844 },
		deviceScaleFactor: 3,
		isMobile: true,
		extraHTTPHeaders: { "Sec-GPC": "1" },
	});
	await context.addInitScript(() => {
		Object.defineProperty(navigator, "globalPrivacyControl", { value: true });
		new PerformanceObserver((list) => {
			for (const { startTime, element } of list.getEntries())
				window.largest = { at: startTime, what: element?.tagName.toLowerCase() ?? "gone" };
		}).observe({ type: "largest-contentful-paint", buffered: true });
	});
	const page = await context.newPage();
	const cdp = await context.newCDPSession(page);
	await cdp.send("Network.enable");
	await cdp.send("Network.emulateNetworkConditions", {
		offline: false,
		latency: 150,
		downloadThroughput: (1.6 * 1024 * 1024) / 8,
		uploadThroughput: (750 * 1024) / 8,
	});
	await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
	await page.goto(HOME, { waitUntil: "networkidle", timeout: 60_000 });
	const { largest } = await page.evaluate(() => ({ largest: window.largest }));
	await context.close();
	if (!largest) throw new Error("the page drew nothing");
	return largest;
}

try {
	const visits = [];
	for (let i = 0; i < VISITS; i++) visits.push(await visit());
	visits.sort((a, b) => a.at - b.at);
	const middle = visits[Math.floor(VISITS / 2)];
	const seconds = (ms) => (ms / 1000).toFixed(1);
	console.log(
		`first screen after ${seconds(middle.at)} s, the ${middle.what} (${visits.map((v) => seconds(v.at)).join(", ")})`,
	);
	if (middle.at > LIMIT) {
		console.error(`slower than ${seconds(LIMIT)} s`);
		process.exitCode = 1;
	}
} finally {
	await browser.close();
}
