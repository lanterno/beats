/** The keeper, wired to the browser: storage, the toolbar badge and the clock. */
import { APP_NAME } from "./brand.ts";
import { badge } from "./lib/time.ts";
import type { Answer, Ask, Stored } from "./messages.ts";
import { createKeeper } from "./tracker/keeper.ts";
import type { Running } from "./tracker/types.ts";

/** Counts the badge up, while a timer runs. */
const TICK = "tick";
/** Asks a connected account whether another device changed the timer. Rare on
 * purpose: opening the popup asks too, and every browser left open asks all day. */
const POLL = "poll";
const POLL_MINUTES = 5;

const stored = () => chrome.storage.local.get() as Promise<Stored>;

async function setBadge(text: string, title: string): Promise<void> {
	await Promise.all([
		chrome.action.setBadgeText({ text }),
		// The accent and the ink on it (styles/theme.css).
		chrome.action.setBadgeBackgroundColor({ color: "#F2B233" }),
		chrome.action.setBadgeTextColor({ color: "#2B3A44" }),
		chrome.action.setTitle({ title }),
	]);
}

function paintBadge(running: Running | null): Promise<void> {
	return running
		? setBadge(badge(Date.now() - running.start), `${APP_NAME}: timer running`)
		: setBadge("", APP_NAME);
}

/** The key was refused and the badge says so. The refresh that follows a refusal
 * would paint over it before anybody looked. */
let failed = false;

const keeper = createKeeper({
	read: stored,
	write: (change) => chrome.storage.local.set(change),
	remove: (...keys) => chrome.storage.local.remove(keys),
	async paint(running) {
		if (!failed) await paintBadge(running);
		if (!running) {
			await chrome.alarms.clear(TICK);
			return;
		}
		// On the timer's own minutes, so the badge turns when the popup does.
		const passed = (Date.now() - running.start) % 60_000;
		await chrome.alarms.create(TICK, {
			when: Date.now() + 60_000 - passed,
			periodInMinutes: 1,
		});
	},
	now: () => Date.now(),
	newId: () => crypto.randomUUID(),
	timeZone: () => Intl.DateTimeFormat().resolvedOptions().timeZone,
	fetch: (...args) => fetch(...args),
});

// Every listener is added as the file runs: the browser stops this script when
// it is idle and starts it again for the event it is listening for.

chrome.runtime.onMessage.addListener(
	(ask: Ask, _sender, reply: (answer: Answer) => void): boolean => {
		failed = false;
		keeper.answer(ask).then(reply, (error) => {
			console.error(error);
			reply({ ok: false, error: "Something went wrong." });
		});
		return true;
	},
);

chrome.commands.onCommand.addListener((command) => {
	if (command !== "toggle-timer") return;
	// Nothing is open to say why it failed: the badge says that it did, until
	// the next tick, change or look at the popup.
	failed = false;
	void keeper.toggle().then((answer) => {
		failed = !answer.ok;
		if (!answer.ok) return setBadge("!", `${APP_NAME}: ${answer.error}`);
	});
});

chrome.alarms.onAlarm.addListener(async ({ name }) => {
	failed = false;
	if (name === TICK) await paintBadge((await stored()).view?.running ?? null);
	if (name === POLL) await keeper.poll();
});

async function wake(): Promise<void> {
	await chrome.alarms.create(POLL, { periodInMinutes: POLL_MINUTES });
	await keeper.answer({ type: "refresh" });
}
chrome.runtime.onInstalled.addListener(() => void wake());
chrome.runtime.onStartup.addListener(() => void wake());
