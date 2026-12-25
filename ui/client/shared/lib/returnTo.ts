/**
 * Where to go once signed in. A page behind `ProtectedRoute` opened while
 * signed out — an organisation's invite URL in a mail, a project link on a
 * new machine — sends the visitor to sign in; without this, the path they came
 * for was lost on the way. The path is kept for this tab alone (sessionStorage)
 * and taken once.
 *
 * A page somebody was on as they signed out is theirs: it is there when they
 * sign in again, and not for the next person in the tab. But for the pages a
 * link brings whoever opens it to, who may have signed out to open it as
 * another account.
 *
 * Only a path on this origin is ever returned: a stored value that does not
 * start with a single `/` — an absolute URL, a protocol-relative one — is
 * dropped, so nothing here can send a sign-in to another site.
 */

import { sessionAccountId } from "@/shared/session";

const KEY = "beats_return_to";
const ACCOUNT_KEY = "beats_return_to_account";
const FOR_WHOEVER_OPENS_IT = [
	"/organisations/join",
	"/connect-assistant",
	"/connect-browser",
	"/assistant-requests/",
];

type Storage = Pick<globalThis.Storage, "getItem" | "setItem" | "removeItem">;

function store(): Storage | null {
	try {
		return window.sessionStorage;
	} catch {
		return null;
	}
}

/**
 * Keep `path` (with its search and what is behind its `#`) for after sign-in. The homepage itself is not
 * worth keeping. `left` is the account that was on it until now, if any.
 */
export function rememberReturnTo(
	path: string,
	left: string | null = null,
	storage: Storage | null = store(),
): void {
	if (!storage || !isLocalPath(path) || path === "/" || path === "/app") return;
	storage.setItem(KEY, path);
	if (left === null || FOR_WHOEVER_OPENS_IT.some((page) => path.startsWith(page))) {
		storage.removeItem(ACCOUNT_KEY);
	} else {
		storage.setItem(ACCOUNT_KEY, left);
	}
}

/** Whether the page kept is an invitation's: whoever follows one often has no account yet. */
export function cameWithInvitation(storage: Storage | null = store()): boolean {
	return storage?.getItem(KEY)?.startsWith("/organisations/join") ?? false;
}

/** The path kept for `account`, the one now signed in, if any; cleared on the way out. */
export function takeReturnTo(
	account: string | null = sessionAccountId(),
	storage: Storage | null = store(),
): string | null {
	if (!storage) return null;
	const path = storage.getItem(KEY);
	const left = storage.getItem(ACCOUNT_KEY);
	storage.removeItem(KEY);
	storage.removeItem(ACCOUNT_KEY);
	if (left !== null && left !== account) return null;
	return path !== null && isLocalPath(path) ? path : null;
}

function isLocalPath(path: string): boolean {
	return path.startsWith("/") && !path.startsWith("//") && !path.includes("\\");
}
