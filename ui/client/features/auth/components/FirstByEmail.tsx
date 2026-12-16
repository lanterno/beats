import { useState } from "react";
import { describeError } from "@/shared/api";
import { takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { createAccountByEmail } from "../api/authApi";
import type { FirstSignInWaiting } from "../lib/firstSignIn";
import { hasCode, wasRefused } from "../lib/refused";
import { Alert } from "./Alert";
import { LEAD, LINKISH_QUIET, TITLE } from "./styles";
import { WhoCame } from "./WhoCame";

/** There is nothing left to ask: the question was answered, or the address taken since. */
const OVER = ["SIGN_UP_OVER", "ADDRESS_ON_ACCOUNT", "EMAIL_SIGN_IN_OFF"];

/**
 * What somebody is asked who signed in with an address that is on no account: the same
 * as one a provider vouched for (`FirstSignIn`), with the address shown to be theirs
 * already. Where an account was made with it and never confirmed it, that one is most
 * likely theirs, and is what is asked about first.
 */
export function FirstByEmail({
	asked,
	onChange,
	onMade,
	onLeave,
}: {
	asked: FirstSignInWaiting;
	onChange: (next: FirstSignInWaiting) => void;
	/** The account is there, and this signs in to it. */
	onMade: (token: string) => Promise<void>;
	/** Back to where a sign-in begins, and why where that was not their doing. */
	onLeave: (why?: string) => void;
}) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [closedBefore] = useState(asked.closed);
	const { unconfirmed } = asked;

	const create = async () => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			await onMade(await createAccountByEmail(asked.ticket));
		} catch (err) {
			const why = describeError(err, "That did not work. Try again.");
			if (hasCode(err, OVER)) onLeave(why);
			else if (hasCode(err, ["SIGNUPS_PAUSED"])) onChange({ ...asked, closed: "paused" });
			else setError(wasRefused(err) ? why : "The answer got lost. Try again.");
		} finally {
			setBusy(false);
		}
	};

	const have = (
		<Button
			variant={unconfirmed ? "default" : "outline"}
			className="w-full"
			size="lg"
			disabled={busy}
			onClick={() => onChange({ ...asked, claiming: true })}
		>
			{unconfirmed ? "Sign in to it" : "I already have one"}
		</Button>
	);
	const make = !asked.closed && (
		<div className="space-y-2">
			<p className={LEAD}>
				Anyone who can read this mailbox can open the account, and take off what you add later. If
				an employer or a school runs it, go back and use one of your own.
			</p>
			<Button
				variant="outline"
				className="w-full"
				size="lg"
				disabled={busy}
				onClick={() => void create()}
			>
				{busy ? "One moment..." : unconfirmed ? "Make a new account" : "Create an account"}
			</Button>
			{unconfirmed && <p className={LEAD}>The other one will not be able to use this address.</p>}
		</div>
	);

	return (
		<div className="space-y-6">
			<h1 ref={takeFocus} tabIndex={-1} className={TITLE}>
				{unconfirmed
					? "You may have an account already"
					: "This address doesn't open an account yet"}
			</h1>
			<Alert why={error} />
			<WhoCame asked={asked} />
			<p className="text-sm text-muted-foreground text-center">
				{unconfirmed
					? "An account was made with it, but the address was never confirmed, so it doesn't sign you in."
					: "If you have an account, it may not know this address yet."}
			</p>
			{asked.closed && (
				<p
					// The answer to their press, where it wasn't so when they were asked.
					ref={closedBefore ? undefined : takeFocus}
					tabIndex={-1}
					className="outline-hidden text-sm text-muted-foreground text-center"
				>
					No new accounts are made at the moment. You can still let this address sign you in to the
					one you have.
				</p>
			)}
			<div className="space-y-4">
				{have}
				{make}
			</div>
			<p className="pt-5 border-t border-border text-center">
				<button type="button" className={LINKISH_QUIET} onClick={() => onLeave()} disabled={busy}>
					Back to sign in
				</button>
			</p>
		</div>
	);
}
