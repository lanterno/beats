/**
 * What `shared/` and `entities/` need from a session, without knowing what a
 * session is.
 *
 * Both layers sit below `features/` and may not import from it. But the API
 * client has to attach a bearer token and drop the session when the server
 * rejects one, and browser storage has to be scoped per account so a shared
 * machine doesn't leak one person's state into another's. So the lower layers
 * declare the port, and `app/` — the one layer allowed to know about both
 * sides — wires the auth feature into it before the first render.
 *
 * Until that wiring runs the port behaves as a signed-out visitor, which is
 * what a caller reaching it that early would be anyway.
 */

import { useSyncExternalStore } from "react";

export interface SessionPort {
	getToken(): string | null;
	/** The token as it is held, ended or not; `getToken` lets go of one that has ended. */
	heldToken?(): string | null;
	/** A stable per-account key for scoping browser storage. Null when signed out. */
	getUserKey(): string | null;
	/** Notify on any change to the above. Returns the unsubscribe. */
	subscribe(onChange: () => void): () => void;
	/**
	 * Whether another token for the same account stands where the server refused this
	 * one: this tab has changed it since, or another tab has, whose token is taken up.
	 */
	replaced?(refused: string): boolean;
	/** Drop local session state — the server has already rejected us. */
	clear(): void;
	/** Tell the server first, then drop local state. Never rejects. */
	signOut(): Promise<void>;
}

const signedOut: SessionPort = {
	getToken: () => null,
	getUserKey: () => null,
	subscribe: () => () => {},
	clear: () => {},
	signOut: async () => {},
};

let port: SessionPort = signedOut;

export function provideSession(impl: SessionPort): void {
	port = impl;
}

export function sessionToken(): string | null {
	return port.getToken();
}

/**
 * The signed-in account's id — the session token's `sub` — or null when
 * signed out or unreadable. Synchronous, unlike the user key, which waits on
 * `/me`: the write queue stamps every queued write with the account it was
 * made under, and a write can be made before `/me` has answered.
 */
export function sessionAccountId(): string | null {
	return accountIdOf(port.getToken());
}

/** The account the page is still open for, even where its session has just ended. */
export function heldAccountId(): string | null {
	return accountIdOf(port.heldToken?.() ?? port.getToken());
}

/** The same for a token nobody is signed in with yet. */
export function accountIdOf(token: string | null): string | null {
	if (!token) return null;
	try {
		const base64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
		const sub = JSON.parse(atob(base64)).sub;
		return typeof sub === "string" && sub !== "" ? sub : null;
	} catch {
		return null;
	}
}

export function tokenReplaced(refused: string): boolean {
	return port.replaced?.(refused) ?? false;
}

export function endSession(): void {
	port.clear();
}

export function signOut(): Promise<void> {
	return port.signOut();
}

// Module-level so useSyncExternalStore sees stable references and doesn't
// resubscribe on every render.
const subscribe = (onChange: () => void) => port.subscribe(onChange);
const getUserKey = () => port.getUserKey();

/** The storage-scoping key for the signed-in account, or null. Reactive. */
export function useSessionUserKey(): string | null {
	return useSyncExternalStore(subscribe, getUserKey);
}
