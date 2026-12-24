import { rememberReturnTo, takeReturnTo } from "@/shared/lib";
import { sessionAccountId } from "@/shared/session";

/**
 * Leave for a provider by `start`, and come back to this page
 * (`pages/sso-callback`). It takes the place of a page kept by a trip that was
 * never finished, and is kept no longer where this one can't start.
 */
export async function comeBackHere(start: () => Promise<void>): Promise<void> {
	takeReturnTo();
	const { pathname, search, hash } = window.location;
	rememberReturnTo(pathname + search + hash, sessionAccountId());
	try {
		await start();
	} catch (error) {
		takeReturnTo();
		throw error;
	}
}
