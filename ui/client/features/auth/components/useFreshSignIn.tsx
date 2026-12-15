import { useState } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { ApiError } from "@/shared/api";
import { signOut } from "@/shared/session";
import { useConfirm } from "@/shared/ui";
import { listCredentials, reauthenticate } from "../api/authApi";
import { withFreshSignIn } from "../lib/freshSignIn";

/**
 * Letting an assistant in, by a token or by signing in, adding a passkey and
 * linking a single sign-on account each leave a way in that outlasts the session, so the API asks for a
 * sign-in from the last ten minutes before any of them (403 REAUTH_REQUIRED,
 * docs/account-controls.md § Fresh sign-in). This asks the person to confirm
 * it's them with a passkey, which renews the session, and the call is sent once
 * more. An account with no passkey can only sign in again through its provider,
 * which `providerOnly` says, for `SignInAgainNote` to explain.
 *
 * `why` is the confirmation's text: what the act gives, and what happens once
 * the passkey has answered.
 */
export function useFreshSignIn(why: string) {
	const [providerOnly, setProviderOnly] = useState(false);
	const { confirm, confirmDialog } = useConfirm();

	/**
	 * True once the passkey has signed the person in again. A list of passkeys
	 * that can't be read is no reason not to ask; the API answers NO_PASSKEY if
	 * there are none.
	 */
	const stepUp = async (): Promise<boolean> => {
		const passkeys = await listCredentials().catch(() => null);
		if (passkeys?.length === 0) {
			setProviderOnly(true);
			return false;
		}
		const ok = await confirm({
			title: "Confirm it's you",
			detail: why,
			confirmLabel: "Use my passkey",
		});
		if (!ok) return false;
		try {
			await reauthenticate();
			return true;
		} catch (error) {
			if (error instanceof ApiError && error.code === "NO_PASSKEY") {
				setProviderOnly(true);
				return false;
			}
			if (error instanceof Error && error.name === "NotAllowedError") {
				toast.error("Confirming with your passkey was cancelled or timed out.");
				return false;
			}
			throw error;
		}
	};

	/** `call`, asked again after a fresh sign-in if the API wants one; null if none was given. */
	const freshly = <T,>(call: () => Promise<T>): Promise<T | null> => withFreshSignIn(call, stepUp);

	return { freshly, providerOnly, setProviderOnly, confirmDialog };
}

/**
 * What an account that signs in only through single sign-on is told when an
 * act needs a fresh sign-in: sign out, sign in through the provider, and do it
 * straight after. `act` finishes "… and {act} straight after". A page that has
 * something to keep until the person is back does it in `beforeLeaving`.
 */
export function SignInAgainNote({
	needs,
	act,
	beforeLeaving,
}: {
	needs: string;
	act: string;
	beforeLeaving?: () => void;
}) {
	const navigate = useNavigate();
	const handleSignOut = async () => {
		beforeLeaving?.();
		await signOut();
		navigate("/");
	};
	return (
		<p className="text-[12.5px] leading-normal text-muted-foreground">
			{needs} needs a sign-in from the last ten minutes, and this account signs in through single
			sign-on. Sign out, sign in again through your provider, and {act} straight after.{" "}
			<button
				type="button"
				onClick={handleSignOut}
				className="text-accent-ink text-[12.5px] font-bold hover:underline underline-offset-[3px] rounded-full focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
			>
				Sign out
			</button>
		</p>
	);
}
