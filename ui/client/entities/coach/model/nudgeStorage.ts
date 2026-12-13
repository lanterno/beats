/**
 * Where the web app keeps Pete's nudges between polls: the switches, and the
 * keys already raised. Both are per account and in this browser only, like
 * the project pins (`entities/project/model/pins.ts`): another device has
 * switches of its own, and a shared browser keeps one person's apart from
 * another's.
 */

import { useCallback, useEffect, useState } from "react";
import { useSessionUserKey } from "@/shared/session";
import { NUDGE_SWITCHES_OFF, type NudgeSwitches, type NudgeSwitchId, rememberKeys } from "./nudges";

const SWITCHES_PREFIX = "beats:nudge-switches:v1";
const RAISED_PREFIX = "beats:nudges-raised:v1";
/** Same-tab broadcast: `storage` only fires in the other tabs. */
const CHANGED = "beats:nudge-switches-changed";

const switchesKey = (userKey: string) => `${SWITCHES_PREFIX}:${userKey}`;
const raisedKey = (userKey: string) => `${RAISED_PREFIX}:${userKey}`;

export type NotificationAccess = NotificationPermission | "unsupported";

/** Whether this browser lets the page notify: granted, denied, not asked, or no API at all. */
export function notificationAccess(): NotificationAccess {
	return typeof window !== "undefined" && "Notification" in window
		? Notification.permission
		: "unsupported";
}

function readJson(key: string): unknown {
	try {
		const raw = window.localStorage.getItem(key);
		return raw === null ? null : JSON.parse(raw);
	} catch {
		return null;
	}
}

function writeJson(key: string, value: unknown): void {
	try {
		window.localStorage.setItem(key, JSON.stringify(value));
	} catch {
		// quota, private mode: the switches just don't stick
	}
}

/** The account's switches; any not stored as on is off, the web's default. */
export function readNudgeSwitches(userKey: string | null): NudgeSwitches {
	const stored = userKey ? readJson(switchesKey(userKey)) : null;
	if (typeof stored !== "object" || stored === null) return { ...NUDGE_SWITCHES_OFF };
	const on = stored as Record<string, unknown>;
	const out = { ...NUDGE_SWITCHES_OFF };
	for (const id of Object.keys(out) as NudgeSwitchId[]) out[id] = on[id] === true;
	return out;
}

export function writeNudgeSwitch(userKey: string, id: NudgeSwitchId, on: boolean): void {
	writeJson(switchesKey(userKey), { ...readNudgeSwitches(userKey), [id]: on });
	window.dispatchEvent(new CustomEvent(CHANGED));
}

/** The keys of the nudges already raised in this browser for the account. */
export function readRaisedNudges(userKey: string): Set<string> {
	const stored = readJson(raisedKey(userKey));
	if (!Array.isArray(stored)) return new Set();
	return new Set(stored.filter((k): k is string => typeof k === "string"));
}

export function rememberRaisedNudges(userKey: string, keys: readonly string[]): void {
	if (keys.length === 0) return;
	writeJson(raisedKey(userKey), rememberKeys([...readRaisedNudges(userKey)], keys));
}

/**
 * The signed-in account's switches and the browser's permission, kept current
 * across components and tabs. `setSwitch` turning one on asks the browser for
 * permission if it has not been asked, and `askPermission` asks again after a
 * dismissed prompt: the only places the web app asks on Pete's behalf, each
 * inside the person's click.
 */
export function useNudgeSwitches(): {
	switches: NudgeSwitches;
	access: NotificationAccess;
	setSwitch: (id: NudgeSwitchId, on: boolean) => void;
	askPermission: () => void;
} {
	const userKey = useSessionUserKey();
	const [switches, setSwitches] = useState(() => readNudgeSwitches(userKey));
	const [access, setAccess] = useState(notificationAccess);

	useEffect(() => {
		const refresh = () => {
			setSwitches(readNudgeSwitches(userKey));
			setAccess(notificationAccess());
		};
		refresh();
		const key = userKey ? switchesKey(userKey) : null;
		const onStorage = (e: StorageEvent) => {
			if (e.key === null || e.key === key) refresh();
		};
		window.addEventListener(CHANGED, refresh);
		window.addEventListener("storage", onStorage);
		return () => {
			window.removeEventListener(CHANGED, refresh);
			window.removeEventListener("storage", onStorage);
		};
	}, [userKey]);

	const setSwitch = useCallback(
		(id: NudgeSwitchId, on: boolean) => {
			if (!userKey) return;
			writeNudgeSwitch(userKey, id, on);
			if (on && notificationAccess() === "default") askNotificationPermission();
		},
		[userKey],
	);

	return { switches, access, setSwitch, askPermission: askNotificationPermission };
}

/**
 * Asks the browser whether the page may notify. Only ever called from a
 * click, so the browser counts it as the person's own request. The answer is
 * broadcast so the poller, which reads only while permission is granted,
 * starts at once.
 */
function askNotificationPermission(): void {
	if (notificationAccess() !== "default") return;
	void Notification.requestPermission().then(() => window.dispatchEvent(new CustomEvent(CHANGED)));
}
