import { type SyntheticEvent, useState } from "react";
import { ApiError, describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { createAccount, sendFirstSignInCode } from "../api/authApi";
import { type FirstSignInWaiting, whoCame } from "../lib/firstSignIn";
import { wasRefused } from "../lib/refused";
import { Alert } from "./Alert";
import { CodeEntry } from "./CodeEntry";
import { FIELD, LABEL, LEAD, LINKISH_QUIET, TITLE } from "./styles";
import { WhoCame } from "./WhoCame";

type View = "question" | "address" | "code";

/**
 * What somebody is asked whom a provider vouched for and no account knows: make an
 * account, or link this to the one they have (docs/account-controls.md § A first
 * sign-in through a provider). Neither is pressed for, since a second account made by
 * mistake is what the question is there to prevent.
 */
export function FirstSignIn({
	asked,
	onChange,
	onMade,
	onLeave,
}: {
	asked: FirstSignInWaiting;
	/** More is known, or they chose to claim it. */
	onChange: (next: FirstSignInWaiting) => void;
	/** The account is there, and this signs in to it. */
	onMade: (token: string) => Promise<void>;
	/** Back to where a sign-in begins, and why where that was not their doing. */
	onLeave: (why?: string) => void;
}) {
	const [view, setView] = useState<View>(asked.code ? "code" : "question");
	const [address, setAddress] = useState(asked.code?.email ?? asked.email ?? "");
	/** The address is on an account, which may well be their own. */
	const [taken, setTaken] = useState(false);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const provider = asked.provider_name;
	const [closedBefore] = useState(asked.closed);

	const show = (next: View) => {
		setError(null);
		setView(next);
	};

	const refused = (err: ApiError) => {
		const why = describeError(err, "That did not work. Try again.");
		const start = { ...asked, code: undefined };
		switch (err.code) {
			case "SIGN_UP_OVER":
				onLeave(why);
				return;
			case "SIGNUPS_PAUSED":
			case "SSO_SIGNUP_CLOSED":
				onChange({ ...start, closed: err.code === "SIGNUPS_PAUSED" ? "paused" : "provider" });
				show("question");
				return;
			case "ADDRESS_ON_ACCOUNT":
				onChange(start);
				setTaken(true);
				show("question");
				break;
			// Mail was turned on or off since they were asked.
			case "EMAIL_CODE_REQUIRED":
				onChange({ ...start, address: "code" });
				show("address");
				break;
			case "MAIL_OFF":
				onChange({ ...start, address: "none" });
				show("question");
				break;
		}
		setError(why);
	};

	const attempt = async (what: () => Promise<void>, lost: string) => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			await what();
		} catch (err) {
			if (err instanceof ApiError && wasRefused(err)) refused(err);
			else setError(lost);
		} finally {
			setBusy(false);
		}
	};

	const create = (code?: string) =>
		attempt(async () => {
			const confirmed = code && asked.code ? { code_ticket: asked.code.ticket, code } : {};
			await onMade(await createAccount({ ticket: asked.ticket, ...confirmed }));
		}, "The answer got lost. Try again.");

	const sendCode = (to: string) =>
		attempt(
			async () => {
				const sent = await sendFirstSignInCode(asked.ticket, to);
				const askedAt = Date.now();
				const resendAt = askedAt + sent.resend_in_seconds * 1000;
				onChange({ ...asked, code: { ticket: sent.ticket, email: to, askedAt, resendAt } });
				show("code");
			},
			asked.code
				? "The answer got lost. If another code comes, it won't work here: send one more."
				: "The answer got lost. Try again.",
		);

	const submitAddress = (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		void sendCode(address);
	};

	const anotherAddress = () => {
		setAddress("");
		onChange({ ...asked, code: undefined });
		show("address");
	};

	if (view === "code" && asked.code) {
		return (
			<div className="space-y-6">
				<h1 key="code" ref={takeFocus} tabIndex={-1} className={TITLE}>
					Confirm your email
				</h1>
				<Alert why={error} />
				<CodeEntry
					// Empty for each new code.
					key={asked.code.ticket}
					sentTo={asked.code.email}
					resendAt={asked.code.resendAt}
					busy={busy}
					onCode={(code) => void create(code)}
					onResend={() => void sendCode(asked.code?.email ?? address)}
					onLeave={anotherAddress}
					leaveLabel="Use another address"
				/>
			</div>
		);
	}

	if (view === "address") {
		return (
			<div className="space-y-6">
				<h1 key="address" ref={takeFocus} tabIndex={-1} className={TITLE}>
					Which address should your account have?
				</h1>
				<Alert why={error} />
				<form onSubmit={submitAddress} className="space-y-4">
					<div>
						<label htmlFor="first-email" className={LABEL}>
							Email
						</label>
						<input
							id="first-email"
							type="email"
							autoComplete="email"
							required
							value={address}
							onChange={(e) => setAddress(e.target.value)}
							placeholder="you@example.com"
							className={FIELD}
						/>
					</div>
					<p className={LEAD}>We send a code to it, to see that it is yours.</p>
					<Button type="submit" className="w-full" size="lg" disabled={busy || !address}>
						{busy ? "One moment..." : "Send the code"}
					</Button>
				</form>
				<p className="text-center">
					<button
						type="button"
						className={LINKISH_QUIET}
						onClick={() => show("question")}
						disabled={busy}
					>
						Back
					</button>
				</p>
			</div>
		);
	}

	const claimable = whoCame(asked) !== null;
	const another = (
		<button type="button" className={LINKISH_QUIET} onClick={anotherAddress} disabled={busy}>
			Use another address
		</button>
	);

	return (
		<div className="space-y-6">
			<h1 key="question" ref={takeFocus} tabIndex={-1} className={TITLE}>
				No {APP_NAME} account is linked to this {provider} account
			</h1>
			<Alert why={error} />
			<WhoCame asked={asked} />
			{asked.closed && (
				<p
					// The answer to their press, where it wasn't so when they were asked.
					ref={closedBefore ? undefined : takeFocus}
					tabIndex={-1}
					className="outline-hidden text-sm text-muted-foreground text-center"
				>
					{asked.closed === "paused"
						? "No new accounts are made at the moment. You can still link it to the one you have."
						: `${provider} makes no new accounts here. You can still link it to the one you have.`}
				</p>
			)}
			<div className="space-y-2">
				{!asked.closed && !taken && (
					<Button
						variant="outline"
						className="w-full"
						size="lg"
						disabled={busy}
						onClick={() => (asked.address === "code" ? show("address") : void create())}
					>
						{busy ? "One moment..." : "Create an account"}
					</Button>
				)}
				{claimable && (
					<Button
						variant="outline"
						className="w-full"
						size="lg"
						disabled={busy}
						onClick={() => onChange({ ...asked, code: undefined, claiming: true })}
					>
						I already have one
					</Button>
				)}
			</div>
			{!claimable && (
				<p className={LEAD}>
					{provider} tells us neither an address nor a name for it. To link it to an account you
					have, sign in to that account and link it in Settings, under Security.
				</p>
			)}
			{!asked.closed && taken && <p className="text-center">{another}</p>}
			{!asked.closed && !taken && asked.address === "kept" && (
				<p className="text-sm text-muted-foreground text-center">
					A new account gets the address{" "}
					<span className="text-foreground font-medium break-words">{asked.email}</span>. {another}
				</p>
			)}
			<p className="pt-5 border-t border-border text-center">
				<button type="button" className={LINKISH_QUIET} onClick={() => onLeave()} disabled={busy}>
					Back to sign in
				</button>
			</p>
		</div>
	);
}
