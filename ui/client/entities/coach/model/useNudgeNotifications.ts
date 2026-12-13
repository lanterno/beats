/**
 * Raises Pete's nudges as browser notifications from an open tab, as the
 * companion raises them from its poll (docs/pete.md, *Pete speaks first: nudges*).
 * Mounted once, in the authenticated layout.
 *
 * Reads only while a switch is on and the browser lets the page notify; it
 * never asks for permission itself (Settings does, when a switch is turned
 * on). Each nudge is raised once per key in this browser: the raised keys are
 * stored per account, and the check and the write happen under a Web Lock
 * named for the account, so two open tabs reading the same list cannot both
 * raise it. The notification's `tag` is the key as well, so a browser without
 * Web Locks still collapses a duplicate into one.
 */

import { useEffect } from "react";
import { useNavigate } from "react-router";
import { useSessionUserKey } from "@/shared/session";
import { useNudges } from "../api";
import { readRaisedNudges, rememberRaisedNudges, useNudgeSwitches } from "./nudgeStorage";
import { anyNudgeOn, type Nudge, nudgeIcon, nudgesToRaise, nudgeTarget } from "./nudges";

/** Run `task` holding the account's lock, where the browser has Web Locks. */
function withAccountLock(userKey: string, task: () => void): void {
	const locks = typeof navigator !== "undefined" ? navigator.locks : undefined;
	if (!locks) {
		task();
		return;
	}
	void locks.request(`beats:nudges:${userKey}`, () => task()).catch(() => {});
}

export function useNudgeNotifications(): void {
	const userKey = useSessionUserKey();
	const navigate = useNavigate();
	const { switches, access } = useNudgeSwitches();
	const enabled = userKey !== null && access === "granted" && anyNudgeOn(switches);
	const { data } = useNudges({ enabled });

	useEffect(() => {
		if (!enabled || !userKey || data === undefined) return;
		withAccountLock(userKey, () => {
			// Permission can be withdrawn in the browser's settings at any time.
			if (!("Notification" in window) || Notification.permission !== "granted") return;
			const toRaise = nudgesToRaise(data, switches, readRaisedNudges(userKey));
			// Remembered first: a notification that throws is not raised again
			// every five minutes.
			rememberRaisedNudges(
				userKey,
				toRaise.map((n) => n.key),
			);
			for (const nudge of toRaise) raise(nudge, navigate);
		});
	}, [enabled, userKey, data, switches, navigate]);
}

function raise(nudge: Nudge, navigate: (to: string) => void): void {
	try {
		const notification = new Notification(nudge.title, {
			body: nudge.body,
			icon: nudgeIcon(nudge.mood),
			tag: nudge.key,
		});
		notification.onclick = () => {
			window.focus();
			navigate(nudgeTarget(nudge));
			notification.close();
		};
	} catch {
		// Chrome on Android only notifies through a service worker; nothing to
		// show here, and nothing to retry.
	}
}
