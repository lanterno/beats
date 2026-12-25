/**
 * Which assistants, API keys, passkeys, linked sign-ins, addresses and authenticator
 * apps this browser has told the account about (`widgets/new-access`), by id and each kind apart. It is kept
 * here and never on the server, so that somebody signed in to the account
 * elsewhere cannot dismiss the notice of what they added.
 *
 * An id is always the server's own. All but an assistant's and a key's is the
 * moment it was added: whoever adds a passkey chooses its credential id, so a
 * stranger could take one away and add their own under an id that is known here.
 */
import { accountIdOf, sessionAccountId } from "@/shared/session";
import { getCurrentUser, listCredentials } from "../api/authApi";

export type AccessKind = "assistant" | "key" | "passkey" | "link" | "address" | "app";

const PREFIX: Record<AccessKind, string> = {
	assistant: "beats:assistants-told:v1",
	key: "beats:api-keys-told:v1",
	passkey: "beats:passkeys-told:v1",
	link: "beats:linked-sign-ins-told:v1",
	address: "beats:addresses-told:v1",
	app: "beats:authenticator-apps-told:v1",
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

const OFF = "off:";

/**
 * The authenticator apps among these that nobody here knows to be off: one of them
 * gone is news (`widgets/new-access`). They stay on the list with a mark rather than
 * leave it, or a tab that still has an old answer would take the app for a new one.
 */
export function appsThoughtOn(told: readonly string[]): string[] {
	return told.filter((id) => !id.startsWith(OFF) && !told.includes(OFF + id));
}

/** The same list with all of them known to be off. */
export const withAppsOff = (told: readonly string[]): string[] => [
	...told,
	...appsThoughtOn(told).map((id) => OFF + id),
];

/** The person turned the app off in this browser. */
export function rememberAppOff(account = sessionAccountId()): void {
	const told = account ? readTold("app", account) : null;
	if (account && told) writeTold("app", account, withAppsOff(told));
}

/** How long signing in waits for a list. */
const LIST_PATIENCE_MS = 3000;

const orNone = <T>(list: Promise<T[]>): Promise<T[]> =>
	Promise.race([
		list.catch(() => []),
		new Promise<T[]>((resolve) => setTimeout(resolve, LIST_PATIENCE_MS, [])),
	]);

/**
 * The same for a passkey just registered here, which the API answers for without
 * saying when: the list is read for that. If it can't be, or not soon, they are
 * told of it. `token` is a new account's, before it is signed in to.
 */
export async function rememberOwnPasskey(credentialId: string, token?: string): Promise<void> {
	const passkeys = await orNone(listCredentials(token));
	const own = passkeys.find((p) => p.id === credentialId);
	if (!own) return;
	rememberOwn("passkey", own.created_at, token ? accountIdOf(token) : sessionAccountId());
}

/** The authenticator app just turned on here, which the API answers for without saying when. */
export async function rememberOwnApp(): Promise<void> {
	const app = getCurrentUser().then((user) => user.second_factor?.on_since ?? null);
	for (const since of await orNone(app.then((at) => (at ? [at] : [])))) rememberOwn("app", since);
}

/** The sign-in just linked here, which the API answers for without saying when. */
export async function rememberOwnLink(provider: string): Promise<void> {
	const identities = await orNone(getCurrentUser().then((user) => user.identities));
	const linked = identities.find((identity) => identity.provider === provider);
	if (linked) rememberOwn("link", linked.linked_at);
}

/**
 * What an account just made here began with: its passkey or the sign-in it was made
 * with, and the address confirmed.
 */
export async function rememberSignUp(token: string, credentialId?: string): Promise<void> {
	const account = accountIdOf(token);
	const began = getCurrentUser(token).then(({ identities, addresses = [] }) => [
		...identities.map(({ linked_at }) => ["link", linked_at] as const),
		...addresses.flatMap((a) => (a.proved_at ? [["address", a.proved_at] as const] : [])),
	]);
	await Promise.all([
		credentialId && rememberOwnPasskey(credentialId, token),
		orNone(began).then((own) => {
			for (const [kind, at] of own) rememberOwn(kind, at, account);
		}),
	]);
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
