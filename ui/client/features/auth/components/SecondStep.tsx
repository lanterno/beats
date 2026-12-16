import { type SyntheticEvent, useState } from "react";
import { ApiError, describeError } from "@/shared/api";
import { formatDate, takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { finishSignIn, turnOffSigningIn } from "../api/authApi";
import type { SecondStepWaiting } from "../lib/secondStepWaiting";
import { AppCodeField } from "./CodeField";
import { LINKISH_QUIET } from "./styles";

const isOver = (error: unknown) =>
	error instanceof ApiError && error.code === "SECOND_FACTOR_EXPIRED";

/**
 * The second step of a sign-in: a code from the authenticator app, or the way on for
 * somebody who has none (docs/account-controls.md § The authenticator app). It
 * stands at the end of every sign-in but a passkey's.
 */
export function SecondStep({
	waiting,
	onSession,
	onOver,
	onLeave,
}: {
	waiting: SecondStepWaiting;
	onSession: (token: string) => void;
	/** Once its ticket is good for nothing. The screen stays, to say why. */
	onOver: () => void;
	/** Back to where a sign-in begins. */
	onLeave: () => void;
}) {
	const [code, setCode] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [noCode, setNoCode] = useState(false);
	/** What ended it, where that was not a session. */
	const [over, setOver] = useState<string | null>(null);

	const attempt = async (what: () => Promise<void>) => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			await what();
		} catch (err) {
			const why = describeError(err, "That did not work. Try again.");
			if (isOver(err)) {
				onOver();
				setOver(why);
			} else setError(why);
		} finally {
			setBusy(false);
		}
	};

	const submit = (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		void attempt(async () => onSession(await finishSignIn(waiting.ticket, code)));
	};
	const turnOff = () =>
		attempt(async () => {
			const goesAt = await turnOffSigningIn(waiting.ticket);
			onOver();
			setOver(
				goesAt
					? `Your authenticator app goes off on ${formatDate(goesAt)}. From then on you sign in without a code.`
					: "The authenticator app is off. Sign in again, and no code is asked for. If you never set it up, somebody else is signed in to your account: once you are in, remove what isn't yours in Settings → Security, and sign out everywhere.",
			);
		});

	if (over !== null) {
		return (
			<div className="space-y-5 text-center" role="status">
				<p
					ref={takeFocus}
					tabIndex={-1}
					className="outline-hidden text-sm font-medium text-foreground"
				>
					{over}
				</p>
				<Button onClick={onLeave}>Back to sign in</Button>
			</div>
		);
	}

	const alert = error && (
		<p role="alert" className="text-[12.5px] font-medium text-destructive-ink">
			{error}
		</p>
	);

	if (noCode) {
		return (
			<div className="space-y-4">
				<h1
					ref={takeFocus}
					tabIndex={-1}
					className="outline-hidden font-heading text-lg font-extrabold"
				>
					Sign in without the code?
				</h1>
				<div className="space-y-2 text-sm text-muted-foreground">
					<p>A passkey signs you in with no code, and so does a recovery code in its place.</p>
					<p>
						{waiting.goes_now
							? "With neither, turn the authenticator app off. It was added less than a week ago, so it goes at once."
							: "With neither, turn the authenticator app off. That takes seven days, so that nobody else can do it behind your back: a code typed until then keeps it on."}
					</p>
				</div>
				{alert}
				<Button
					type="button"
					variant="destructive"
					className="w-full"
					onClick={() => void turnOff()}
					disabled={busy}
				>
					{busy
						? "One moment..."
						: waiting.goes_now
							? "Turn the app off"
							: "Turn the app off in seven days"}
				</Button>
				<div className="flex flex-wrap justify-center gap-x-5 gap-y-2">
					<button
						type="button"
						className={LINKISH_QUIET}
						disabled={busy}
						onClick={() => {
							setNoCode(false);
							setError(null);
						}}
					>
						I have a code
					</button>
					<button type="button" className={LINKISH_QUIET} onClick={onLeave} disabled={busy}>
						Use a passkey
					</button>
				</div>
			</div>
		);
	}

	return (
		<form onSubmit={submit} className="space-y-4">
			<h1 className="font-heading text-lg font-extrabold">One more step</h1>
			<p className="text-sm text-muted-foreground">
				Type the code your authenticator app shows for this account.
			</p>
			<AppCodeField value={code} onChange={setCode} />
			{alert}
			<Button type="submit" className="w-full" size="lg" disabled={busy || !code.trim()}>
				{busy ? "One moment..." : "Sign in"}
			</Button>
			<div className="flex flex-wrap justify-center gap-x-5 gap-y-2">
				<button
					type="button"
					className={LINKISH_QUIET}
					disabled={busy}
					onClick={() => {
						setNoCode(true);
						setError(null);
					}}
				>
					{waiting.goes_now ? "I have no code, or never set this up" : "I have no code"}
				</button>
				<button type="button" className={LINKISH_QUIET} onClick={onLeave} disabled={busy}>
					Use a passkey
				</button>
			</div>
		</form>
	);
}
