/**
 * Which assistants this browser has told the account about, by id. It is kept
 * here and never on the server, so that somebody signed in to the account
 * elsewhere cannot dismiss the notice of what they connected.
 */
import { sessionAccountId } from "@/shared/session";

const PREFIX = "beats:assistants-told:v1";
/** Same-tab broadcast: `storage` only fires in the other tabs. */
const CHANGED = "beats:assistants-told-changed";

const keyFor = (account: string) => `${PREFIX}:${account}`;

/** Null when this browser remembers nothing for the account, or can't say. */
export function readTold(account: string): string[] | null {
	try {
		const kept: unknown = JSON.parse(window.localStorage.getItem(keyFor(account)) ?? "null");
		return Array.isArray(kept) ? kept.filter((id): id is string => typeof id === "string") : null;
	} catch {
		return null;
	}
}

/** Replaces what is remembered. Where nothing can be stored, the notice comes back. */
export function writeTold(account: string, ids: readonly string[]): void {
	try {
		window.localStorage.setItem(keyFor(account), JSON.stringify(ids));
	} catch {
		return;
	}
	window.dispatchEvent(new CustomEvent(CHANGED));
}

/**
 * One the person has just made in this browser, whose id the API answered with:
 * no news to them. A browser that remembers nothing yet is left so, since one
 * id alone would make news of every assistant they have.
 */
export function rememberOwnAssistant(id: string): void {
	const account = sessionAccountId();
	const told = account && readTold(account);
	if (account && told) writeTold(account, [...told, id]);
}

/** Calls back when this tab or another remembers more for the account. */
export function onToldChange(account: string, callback: () => void): () => void {
	const onStorage = (e: StorageEvent) => {
		if (e.key === keyFor(account)) callback();
	};
	window.addEventListener(CHANGED, callback);
	window.addEventListener("storage", onStorage);
	return () => {
		window.removeEventListener(CHANGED, callback);
		window.removeEventListener("storage", onStorage);
	};
}
