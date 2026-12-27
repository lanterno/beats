/**
 * Wires the auth feature into the session port that `shared/` and `entities/`
 * read through. `app/` is the only layer allowed to import from both sides,
 * which is the whole reason the port exists — see `shared/session`.
 *
 * Called from `main.tsx` before the first render, so no component can observe
 * the signed-out default that the port starts with.
 */

import {
	clearSessionToken,
	dropSessionToken,
	getAuthUserKey,
	getSessionToken,
	heldSessionToken,
	logout,
	replacedToken,
	subscribeToAuth,
} from "@/features/auth";
import { provideSession, sessionAccountId } from "@/shared/session";
import { queryClient } from "./providers";

/**
 * Empties the query cache when another account signs in. Signing out does not
 * load the page again, so without this the next person in the tab would be shown
 * what the last one had on screen. Not at the sign-out: the page being left
 * would ask for it all again, with no session.
 */
function keepAccountsApart(): void {
	let last: string | null = null;
	subscribeToAuth(() => {
		const account = sessionAccountId();
		if (account === null || account === last) return;
		if (last !== null) queryClient.clear();
		last = account;
	});
}

export function wireSession(): void {
	provideSession({
		getToken: getSessionToken,
		heldToken: heldSessionToken,
		getUserKey: getAuthUserKey,
		subscribe: subscribeToAuth,
		replaced: replacedToken,
		clear: dropSessionToken,
		// The server call is best-effort: a failed revoke must not strand the
		// user in a session they asked to leave, so the local clear runs either
		// way and the caller is never handed a rejection.
		signOut: () =>
			logout()
				.catch(() => {})
				.finally(clearSessionToken),
	});
	keepAccountsApart();
}
