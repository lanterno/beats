/**
 * A route that asks for a recent sign-in — letting an assistant in, adding a
 * passkey, linking a single sign-on account, pairing a device
 * (docs/account-controls.md § Fresh sign-in) — answers 403 REAUTH_REQUIRED to an older session. The SPA
 * then asks the person to show it is them, which renews the session, and
 * sends the same request again.
 */
import { ApiError } from "@/shared/api";

/** Whether a call was refused for want of a recent sign-in. */
export function needsFreshSignIn(error: unknown): boolean {
	return error instanceof ApiError && error.statusCode === 403 && error.code === "REAUTH_REQUIRED";
}

/** Whether the person closed the browser's passkey question, or let it time out. */
export function passkeyGaveUp(error: unknown): boolean {
	return error instanceof Error && error.name === "NotAllowedError";
}

/**
 * Run `call`; when the API asks for a recent sign-in, run `stepUp` and, if it
 * renewed the session, `call` once more. Once: a second refusal is thrown, not
 * asked about again. Null when the person did not renew it (declined, or has no
 * way to here); every other failure is thrown as it came.
 */
export async function withFreshSignIn<T>(
	call: () => Promise<T>,
	stepUp: () => Promise<boolean>,
): Promise<T | null> {
	try {
		return await call();
	} catch (error) {
		if (!needsFreshSignIn(error)) throw error;
	}
	if (!(await stepUp())) return null;
	return call();
}
