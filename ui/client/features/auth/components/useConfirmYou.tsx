import { type SyntheticEvent, useRef, useState } from "react";
import { describeError } from "@/shared/api";
import { Button, Dialog } from "@/shared/ui";
import {
	actOnAppWithCode,
	getCurrentUser,
	reauthenticateWithCode,
	startSsoConfirm,
	type WayIn,
	type WayInAct,
	type WayInActed,
} from "../api/authApi";
import { comeBackHere } from "../lib/comeBackHere";
import { CodeEntry } from "./CodeEntry";
import { AppCodeField } from "./CodeField";
import { useMailedConfirm } from "./useMailedConfirm";

export interface Confirmation {
	title: string;
	/** What is about to happen, and why it asks. */
	detail: string;
	/** When it takes effect, in a paragraph of its own. */
	when?: string;
	/** Goes before "my passkey", "a code" and the provider's name. */
	verb?: string;
	cancelLabel?: string;
	tone?: "danger";
	/** What the confirmation is for. Without it, it renews the sign-in. */
	act?: WayInAct;
	/** For a page that has something to keep while the browser is at the provider, or the
	 * person in their mail. */
	beforeLeaving?: () => void;
}

interface Asked extends Confirmation {
	passkey: boolean;
	providers: WayIn[];
	/** Those a code can be sent to. */
	addresses: string[];
	/** What a code from the authenticator app does here, where it does anything. */
	withCode: ((code: string) => Promise<WayInActed | null>) | null;
}

/** What came of it with a code: what it was for is done, or the sign-in renewed. */
interface Confirmed {
	done: WayInActed | null;
}
type Choice = "passkey" | Confirmed | { provider: WayIn } | { failed: unknown } | null;

/**
 * The person asked to confirm it's them, with whatever their account can do that
 * with: a passkey, here and now, a code from the authenticator app, one sent to an
 * address that signs them in, or an account linked at a provider, for which the browser
 * leaves and comes back to this page (`pages/sso-callback`). With the app on, neither a
 * provider nor an address renews a sign-in any more, and the app's code signs for
 * nothing but that and the app itself (docs/account-controls.md § The authenticator app).
 *
 * `confirmYou` answers "passkey" when they chose it, which the caller then asks for,
 * what came of it when a code was typed, and null when there is nothing more to do:
 * they said no, or the browser is on its way out. It throws what the API refused after
 * a code that was right.
 */
export function useConfirmYou() {
	const [asked, setAsked] = useState<Asked | null>(null);
	const resolver = useRef<((choice: Choice) => void) | null>(null);

	const answer = (choice: Choice) => {
		resolver.current?.(choice);
		resolver.current = null;
		setAsked(null);
	};

	const confirmYou = async (confirmation: Confirmation): Promise<"passkey" | Confirmed | null> => {
		const { act } = confirmation;
		// Where it can't be read, the passkey is offered: the API says if there is none.
		const { ways, app } = await getCurrentUser()
			.then((user) => ({
				ways: user.ways_in.filter((way) => way.confirms),
				app: Boolean(user.second_factor?.on_since),
			}))
			.catch(() => ({ ways: null, app: false }));
		const choice = await new Promise<Choice>((resolve) => {
			resolver.current?.(null);
			resolver.current = resolve;
			const weaker = app && !act ? [] : (ways ?? []);
			setAsked({
				...confirmation,
				passkey: ways === null || ways.some((way) => way.kind === "passkey"),
				providers: weaker.filter((way) => way.kind === "provider"),
				addresses: weaker.filter((way) => way.kind === "address").map((way) => way.id),
				withCode: app ? codeFor(act) : null,
			});
		});
		if (choice === null || choice === "passkey" || "done" in choice) return choice;
		if ("failed" in choice) throw choice.failed;
		confirmation.beforeLeaving?.();
		await comeBackHere(() => startSsoConfirm(choice.provider.id, act));
		return null;
	};

	return {
		confirmYou,
		confirmYouDialog: asked && <ConfirmYou asked={asked} answer={answer} />,
	};
}

function codeFor(act?: WayInAct): Asked["withCode"] {
	if (!act) {
		return async (code) => {
			await reauthenticateWithCode(code);
			return null;
		};
	}
	if (act.kind !== "second_factor") return null;
	return async (code) => {
		await actOnAppWithCode(act.act, code);
		return { act, goes_at: null };
	};
}

function ConfirmYou({ asked, answer }: { asked: Asked; answer: (choice: Choice) => void }) {
	const {
		title,
		detail,
		when,
		verb = "Use",
		cancelLabel = "Cancel",
		tone,
		act,
		beforeLeaving,
		passkey,
		providers,
		addresses,
		withCode,
	} = asked;
	const mailed = useMailedConfirm({
		act,
		addresses,
		beforeLeaving,
		onDone: (done) => answer({ done }),
		onFailed: (failed) => answer({ failed }),
	});
	// Behind a button where there is a passkey, which is the shorter way.
	const [typing, setTyping] = useState(withCode !== null && !passkey);
	const [code, setCode] = useState("");
	const [checking, setBusy] = useState(false);
	const busy = checking || mailed.busy;
	const [error, setError] = useState<string | null>(null);
	const nothing = !passkey && providers.length === 0 && addresses.length === 0 && !withCode;
	const variant = tone === "danger" ? "destructive" : "default";

	// A wrong one is said here, and the next is typed here.
	const submit = async (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		if (busy || !withCode) return;
		setBusy(true);
		setError(null);
		try {
			answer({ done: await withCode(code) });
		} catch (err) {
			setError(describeError(err, "Couldn't check the code. Try again."));
			setBusy(false);
		}
	};
	const why = error ?? mailed.error;
	const alert = why && (
		<p role="alert" className="text-[12.5px] font-medium text-destructive-ink">
			{why}
		</p>
	);
	if (mailed.waiting) {
		return (
			<Dialog
				open
				onClose={() => !busy && answer(null)}
				title={title}
				contentClassName="sm:w-full sm:max-w-[440px]"
			>
				<div className="space-y-4">
					{/* What it is for, which a reload may have put out of mind. */}
					<p className="text-[13px] leading-normal font-medium text-foreground">{detail}</p>
					{alert}
					<CodeEntry
						// Empty for each new code.
						key={mailed.waiting.ticket}
						sentTo={mailed.waiting.email}
						resendAt={mailed.waiting.resendAt}
						busy={busy}
						onCode={(typed) => void mailed.confirm(typed)}
						onResend={mailed.another}
						onLeave={mailed.leave}
						leaveLabel="Confirm another way"
					/>
				</div>
			</Dialog>
		);
	}
	return (
		<Dialog
			open
			onClose={() => !busy && answer(null)}
			title={title}
			contentClassName="sm:w-full sm:max-w-[440px]"
		>
			<div className="space-y-2 text-[13px] leading-normal font-medium text-foreground">
				<p>{detail}</p>
				{when && <p>{when}</p>}
				{providers.length > 0 && (
					<p className="text-muted-foreground">
						With {providers.map(providerName).join(" or ")} you go there to sign in, and come back
						here.
					</p>
				)}
				{nothing && (
					<p>
						Your account has nothing to confirm it with: no passkey, no linked account that still
						signs in here, and no email address that signs you in.
					</p>
				)}
			</div>
			{typing && (
				<form onSubmit={(e) => void submit(e)} className="mt-4 space-y-3">
					<AppCodeField value={code} onChange={setCode} />
					{alert}
					<Button
						type="submit"
						size="sm"
						variant={variant}
						className="w-full"
						disabled={busy || !code.trim()}
					>
						{busy ? "One moment..." : `${verb} the code`}
					</Button>
				</form>
			)}
			{!typing && alert && <div className="mt-3">{alert}</div>}
			<div className="flex flex-wrap justify-end gap-2.5 mt-[18px]">
				<Button
					type="button"
					variant="secondary"
					size="sm"
					onClick={() => answer(null)}
					disabled={busy}
				>
					{nothing ? "Close" : cancelLabel}
				</Button>
				{withCode && !typing && (
					<Button type="button" size="sm" variant="secondary" onClick={() => setTyping(true)}>
						{verb} {addresses.length > 0 ? "the app's code" : "a code"}
					</Button>
				)}
				{addresses.map((address) => (
					<Button
						key={address}
						type="button"
						size="sm"
						variant={passkey || withCode ? "secondary" : variant}
						className="h-auto min-h-9 max-w-full whitespace-normal px-4 py-1.5"
						onClick={() => {
							setError(null);
							mailed.choose(address);
						}}
						disabled={busy}
					>
						<span className="min-w-0 break-words">
							{verb} a code to {address}
						</span>
					</Button>
				))}
				{providers.map((way) => (
					<Button
						key={way.id}
						type="button"
						size="sm"
						variant={passkey || withCode ? "secondary" : variant}
						onClick={() => answer({ provider: way })}
						disabled={busy}
					>
						{verb} {providerName(way)}
					</Button>
				))}
				{passkey && (
					<Button
						type="button"
						size="sm"
						variant={typing ? "secondary" : variant}
						onClick={() => answer("passkey")}
						disabled={busy}
					>
						{verb} my passkey
					</Button>
				)}
			</div>
		</Dialog>
	);
}

const providerName = (way: WayIn) => way.provider_name ?? way.id;
