/**
 * Made-up people in the real app, for the scripts that need some: they sign up with a
 * passkey as anybody would, and what they did is written through the API's own routes.
 * Nothing here reaches the database.
 */
import { chromium } from "@playwright/test";

export const TIMEZONE = "Europe/Zurich";
process.env.TZ = TIMEZONE;

export const APP = process.env.APP_URL ?? "http://localhost:8080";
export const API = process.env.API_URL ?? "http://localhost:7999";
// ───────────────────────── days ─────────────────────────

export const now = new Date();
export const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
export const monday = addDays(today, -((today.getDay() + 6) % 7));

export function addDays(day, n) {
	return new Date(day.getFullYear(), day.getMonth(), day.getDate() + n);
}
export function iso(day) {
	const two = (n) => String(n).padStart(2, "0");
	return `${day.getFullYear()}-${two(day.getMonth() + 1)}-${two(day.getDate())}`;
}
/** `day` at so many minutes past midnight, as the API takes it. */
export function at(day, minutes) {
	return new Date(day.getFullYear(), day.getMonth(), day.getDate(), 0, minutes).toISOString();
}
/** The working days from `first` up to and not including `last`. */
export function workdays(first, last) {
	const days = [];
	for (let day = first; day < last; day = addDays(day, 1)) {
		if (day.getDay() % 6 !== 0) days.push(day);
	}
	return days;
}
/** The same small difference for the same day, on every run. */
export function wobble(n, spread) {
	return ((n * 37 + 11) % (2 * spread + 1)) - spread;
}

// ───────────────────────── people ─────────────────────────

export const browser = await chromium.launch({
	executablePath: process.env.CHROMIUM_PATH || undefined,
	headless: !process.argv.includes("--show"),
});

/** A page of somebody the app does not know, in a browser of their own. */
export async function stranger() {
	const context = await browser.newContext({
		timezoneId: TIMEZONE,
		locale: "en-US",
		deviceScaleFactor: 2,
		reducedMotion: "reduce",
	});
	return context.newPage();
}

/** The API takes five sign-ups a minute from one address. */
let signUps = 0;

/**
 * Somebody new, signed up through the sign-in page, and what they may ask the API.
 * `host` keeps apart two of one name.
 */
export async function signUp(name, host = "example.com") {
	if (signUps++ === 5) {
		console.log("Five have signed up; the next in a minute.");
		await new Promise((resolve) => setTimeout(resolve, 61_000));
		signUps = 1;
	}
	const email = `${name}@${host}`;
	const page = await stranger();
	const cdp = await page.context().newCDPSession(page);
	await cdp.send("WebAuthn.enable");
	await cdp.send("WebAuthn.addVirtualAuthenticator", {
		options: {
			protocol: "ctap2",
			transport: "internal",
			hasResidentKey: true,
			hasUserVerification: true,
			isUserVerified: true,
			automaticPresenceSimulation: true,
		},
	});
	await page.goto(`${APP}/sign-in?new`);
	await page.getByLabel("Email").fill(email);
	await page.getByRole("button", { name: "Continue", exact: true }).click();
	await page.getByRole("button", { name: "Set up a passkey" }).click();
	await page.waitForFunction(() => localStorage.getItem("beats_session_token"));
	const token = await page.evaluate(() => localStorage.getItem("beats_session_token"));

	async function ask(method, path, body, headers = {}) {
		const response = await fetch(`${API}/api${path}`, {
			method,
			headers: {
				Authorization: `Bearer ${token}`,
				"Content-Type": "application/json",
				...headers,
			},
			body: body === undefined ? undefined : JSON.stringify(body),
		});
		if (!response.ok) {
			throw new Error(`${method} ${path}: ${response.status} ${await response.text()}`);
		}
		return response.status === 204 ? null : response.json();
	}
	return { page, ask, email };
}

/** A working day in two halves around lunch, `minutes` long together. */
export async function workDay(ask, projectId, day, n, minutes) {
	const begins = 8 * 60 + 30 + wobble(n, 14);
	const morning = 215 + wobble(n + 3, 20);
	const back = begins + morning + 50 + wobble(n + 5, 12);
	await session(ask, projectId, day, begins, morning);
	await session(ask, projectId, day, back, minutes - morning);
}

export function session(ask, projectId, day, begins, minutes) {
	return ask("POST", "/beats/", {
		project_id: projectId,
		start: at(day, begins),
		end: at(day, begins + minutes),
	});
}
