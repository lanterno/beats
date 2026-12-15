/**
 * Which assistants, passkeys and linked sign-ins this browser has told the
 * account about (`widgets/new-access`), by id and each kind apart. It is kept
 * here and never on the server, so that somebody signed in to the account
 * elsewhere cannot dismiss the notice of what they added.
 *
 * An id is always the server's own. A passkey's and a linked sign-in's is the
 * moment it was added: whoever adds a passkey chooses its credential id, so a
 * stranger could take one away and add their own under an id that is known here.
 */
import { accountIdOf, sessionAccountId } from "@/shared/session";
import { listCredentials } from "../api/authApi";

export type AccessKind = "assistant" | "passkey" | "link";

const PREFIX: Record<AccessKind, string> = {
	assistant: "beats:assistants-told:v1",
	passkey: "beats:passkeys-told:v1",
	link: "beats:linked-sign-ins-told:v1",
};
/** Same-tab broadcast: `storage` only fires in the other tabs. */
const CHANGED = "beats:access-told-changed";

const keyFor = (kind: AccessKind, account: string) => `${PREFIX[kind]}:${account}`;
/** Those made here before the browser had anything to add them to. */
const ownKeyFor = (kind: AccessKind, account: string) => `${keyFor(kind, account)}:own`;

function read(key: string): string[] | null {
	try {
		const kept: unknown = JSON.parse(window.localStorage.getItem(key) ?? "null");
		return Array.isArray(kept) ? kept.filter((id): id is string => typeof id === "string") : null;
	} catch {
		return null;
	}
}

function write(key: string, ids: readonly string[]): void {
	try {
		window.localStorage.setItem(key, JSON.stringify(ids));
	} catch {
		return;
	}
	window.dispatchEvent(new CustomEvent(CHANGED));
}

/** Null when this browser remembers none of the kind for the account, or can't say. */
export function readTold(kind: AccessKind, account: string): string[] | null {
	return read(keyFor(kind, account));
}

/** Replaces what is remembered. Where nothing can be stored, the notice comes back. */
export function writeTold(kind: AccessKind, account: string, ids: readonly string[]): void {
	write(keyFor(kind, account), ids);
}

/** Those the person made here while the browser remembered none of the kind. */
export function readOwn(kind: AccessKind, account: string): string[] {
	return read(ownKeyFor(kind, account)) ?? [];
}

/**
 * One the person has just made in this browser, once the API has said yes: no
 * news to them. A browser that remembers none of the kind yet keeps it apart,
 * since one id alone would make news of every other they have.
 */
export function rememberOwn(kind: AccessKind, id: string, account = sessionAccountId()): void {
	if (!account) return;
	const told = readTold(kind, account);
	if (told) writeTold(kind, account, [...told, id]);
	else write(ownKeyFor(kind, account), [...readOwn(kind, account), id]);
}

/** How long signing in waits for the list. */
const LIST_PATIENCE_MS = 3000;

/**
 * The same for a passkey just registered here, which the API answers for without
 * saying when: the list is read for that. If it can't be, or not soon, they are
 * told of it. `token` is a new account's, before it is signed in to.
 */
export async function rememberOwnPasskey(credentialId: string, token?: string): Promise<void> {
	const passkeys = await Promise.race([
		listCredentials(token).catch(() => []),
		new Promise<[]>((resolve) => setTimeout(resolve, LIST_PATIENCE_MS, [])),
	]);
	const own = passkeys.find((p) => p.id === credentialId);
	if (!own) return;
	rememberOwn("passkey", own.created_at, token ? accountIdOf(token) : sessionAccountId());
}

/** Calls back when this tab or another remembers more for the account. */
export function onToldChange(account: string, callback: () => void): () => void {
	const onStorage = (e: StorageEvent) => {
		if (e.key?.endsWith(`:${account}`)) callback();
	};
	window.addEventListener(CHANGED, callback);
	window.addEventListener("storage", onStorage);
	return () => {
		window.removeEventListener(CHANGED, callback);
		window.removeEventListener("storage", onStorage);
	};
}
