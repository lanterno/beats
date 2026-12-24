/**
 * What the extension's pages ask of the background, which alone writes the
 * storage: a popup closes the moment somebody clicks elsewhere, and would take
 * a request in flight with it.
 */
import type { LocalData } from "./tracker/local.ts";
import type { View } from "./tracker/types.ts";

export type Ask =
	/** Read everything again. */
	| { type: "refresh" }
	| { type: "start"; projectId: string }
	/** With `at`, as of that earlier instant. */
	| { type: "stop"; at?: number }
	/** A stop that the popup offers to go on from. */
	| { type: "pause" }
	/** The running timer began at `at`, before it was started. */
	| { type: "start-earlier"; at: number }
	/** Throw the running timer away. */
	| { type: "discard" }
	/** With `start`, the timer goes onto the new project at once. */
	| { type: "add-project"; name: string; start: boolean }
	| { type: "rename-project"; id: string; name: string }
	| { type: "remove-project"; id: string }
	| { type: "delete-session"; id: string }
	/** The session ended earlier than the timer was stopped. */
	| { type: "end-session"; id: string; end: number }
	| { type: "connect"; token: string; deviceId: string }
	| { type: "disconnect" }
	/** A project kept here now has its place in the account. */
	| { type: "carried-project"; id: string; accountId: string }
	/** A session kept here is in the account: forget it. */
	| { type: "carried-session"; id: string }
	/** Delete everything kept in this browser. */
	| { type: "erase" };

export type Answer = { ok: true } | { ok: false; error: string };

export interface Connection {
	token: string;
	deviceId: string;
}

export interface Paused {
	projectId: string;
	at: number;
}

/** What `storage.local` holds, each under its own key. */
export interface Stored {
	/** The timer with no account. Kept, unread, while one is connected. */
	local?: LocalData;
	connection?: Connection;
	/** The timer was paused here, and nothing has run since. A pause is a stop: neither the
	 * sessions nor the account know of it. */
	paused?: Paused;
	/** What the popup draws: always derived, safe to lose. */
	view?: View;
}
