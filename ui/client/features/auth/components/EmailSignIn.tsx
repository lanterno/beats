import { useState } from "react";
import { describeError } from "@/shared/api";
import { takeFocus } from "@/shared/lib";
import { type EmailSignedIn, startEmailSignIn, verifyEmailSignIn } from "../api/authApi";
import { ANOTHER_MAY_COME, type CodeWaiting, waitingFor } from "../lib/codeWaiting";
import { hasCode, wasRefused } from "../lib/refused";
import { Alert } from "./Alert";
import { CodeEntry } from "./CodeEntry";
import { TITLE } from "./styles";

/** The code was right or of no use, and what is left is to sign in some other way. */
const OTHER_WAY = ["ADDRESS_NO_SIGN_IN", "ACCOUNT_SUSPENDED", "EMAIL_SIGN_IN_OFF"];

/**
 * Signing in by the code sent to an address (docs/account-controls.md § Signing in by
 * email). What comes of a right one is the page's to go on with.
 */
export function EmailSignIn({
	waiting,
	onChange,
	onRight,
	onLeave,
}: {
	waiting: CodeWaiting;
	/** Another code was sent. */
	onChange: (next: CodeWaiting) => void;
	onRight: (answer: EmailSignedIn) => void;
	/** Back to where a sign-in begins, and why where that was not their doing. */
	onLeave: (why?: string) => void;
}) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	const attempt = async (what: () => Promise<void>, lost: string) => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			await what();
		} catch (err) {
			const why = describeError(err, "That did not work. Try again.");
			if (hasCode(err, OTHER_WAY)) onLeave(why);
			else setError(wasRefused(err) ? why : lost);
		} finally {
			setBusy(false);
		}
	};

	const verify = (code: string) =>
		attempt(
			async () => onRight(await verifyEmailSignIn(waiting.ticket, code)),
			"The answer got lost. Try again, or send another code if this one no longer works.",
		);
	const resend = () =>
		attempt(
			async () => onChange(waitingFor(waiting.email, await startEmailSignIn(waiting.email))),
			ANOTHER_MAY_COME,
		);

	return (
		<div className="space-y-6">
			<h1 ref={takeFocus} tabIndex={-1} className={TITLE}>
				Enter your code
			</h1>
			<Alert why={error} />
			<CodeEntry
				// Empty for each new code.
				key={waiting.ticket}
				sentTo={waiting.email}
				resendAt={waiting.resendAt}
				busy={busy}
				onCode={(code) => void verify(code)}
				onResend={() => void resend()}
				onLeave={() => onLeave()}
				leaveLabel="Sign in another way"
			/>
		</div>
	);
}
