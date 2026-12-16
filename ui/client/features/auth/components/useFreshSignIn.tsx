import { toast } from "sonner";
import { reauthenticate } from "../api/authApi";
import { passkeyGaveUp, withFreshSignIn } from "../lib/freshSignIn";
import { useConfirmYou } from "./useConfirmYou";

/**
 * Letting an assistant in, by a token or by signing in, adding a passkey, linking a
 * single sign-on account and pairing a device each leave a way in that outlasts the session,
 * so the API asks for a sign-in from the last ten minutes before any of them (403
 * REAUTH_REQUIRED, docs/account-controls.md § Fresh sign-in). This has the person
 * confirm it's them, which renews the session, and the call is sent once more.
 * Through a provider the browser leaves for that and comes back to the page, where
 * they do it again, so a page with something to keep does it in `beforeLeaving`.
 *
 * `why` is the confirmation's text: what the act gives.
 */
export function useFreshSignIn(why: string, beforeLeaving?: () => void) {
	const { confirmYou, confirmYouDialog } = useConfirmYou();

	/** True once a passkey or a code has renewed the sign-in. */
	const stepUp = async (): Promise<boolean> => {
		const how = await confirmYou({ title: "Confirm it's you", detail: why, beforeLeaving });
		if (how !== "passkey") return how === "confirmed";
		try {
			await reauthenticate();
			return true;
		} catch (error) {
			if (!passkeyGaveUp(error)) throw error;
			toast.error("Confirming with your passkey was cancelled or timed out.");
			return false;
		}
	};

	/** `call`, asked again after a fresh sign-in if the API wants one; null if none was given. */
	const freshly = <T,>(call: () => Promise<T>): Promise<T | null> => withFreshSignIn(call, stepUp);

	return { freshly, confirmDialog: confirmYouDialog };
}
