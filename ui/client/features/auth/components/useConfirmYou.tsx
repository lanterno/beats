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
} from "../api/authApi";
import { comeBackHere } from "../lib/comeBackHere";
import { AppCodeField } from "./CodeField";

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
	/** For a page that has something to keep while the browser is at the provider. */
	beforeLeaving?: () => void;
}

interface Asked extends Confirmation {
	passkey: boolean;
	providers: WayIn[];
	/** What a code from the authenticator app does here, where it does anything. */
	withCode: ((code: string) => Promise<void>) | null;
}

type Choice = "passkey" | "confirmed" | WayIn | null;

/**
 * The person asked to confirm it's them, with whatever their account can do that
 * with: a passkey, here and now, a code from the authenticator app, or an account
 * linked at a provider, for which the browser leaves and comes back to this page
 * (`pages/sso-callback`). With the app on, a provider no longer renews a sign-in,
 * and a code signs for nothing but that and the app itself
 * (docs/account-controls.md § The authenticator app).
 *
 * `confirmYou` answers "passkey" when they chose it, which the caller then asks for,
 * "confirmed" when a code was typed and what it was for is done, and null when there
 * is nothing more to do: they said no, or the browser is on its way out.
 */
export function useConfirmYou() {
	const [asked, setAsked] = useState<Asked | null>(null);
	const resolver = useRef<((choice: Choice) => void) | null>(null);

	const answer = (choice: Choice) => {
		resolver.current?.(choice);
		resolver.current = null;
		setAsked(null);
	};

	const confirmYou = async (
		confirmation: Confirmation,
	): Promise<"passkey" | "confirmed" | null> => {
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
			setAsked({
				...confirmation,
				passkey: ways === null || ways.some((way) => way.kind === "passkey"),
				providers: (app && !act ? [] : ways?.filter((way) => way.kind === "provider")) ?? [],
				withCode: app ? codeFor(act) : null,
			});
		});
		if (choice === null || choice === "passkey" || choice === "confirmed") return choice;
		confirmation.beforeLeaving?.();
		await comeBackHere(() => startSsoConfirm(choice.id, act));
		return null;
	};

	return {
		confirmYou,
		confirmYouDialog: asked && <ConfirmYou asked={asked} answer={answer} />,
	};
}

function codeFor(act?: WayInAct): Asked["withCode"] {
	if (!act) return reauthenticateWithCode;
	return act.kind === "second_factor" ? (code) => actOnAppWithCode(act.act, code) : null;
}

function ConfirmYou({ asked, answer }: { asked: Asked; answer: (choice: Choice) => void }) {
	const {
		title,
		detail,
		when,
		verb = "Use",
		cancelLabel = "Cancel",
		tone,
		passkey,
		providers,
		withCode,
	} = asked;
	// Behind a button where there is a passkey, which is the shorter way.
	const [typing, setTyping] = useState(withCode !== null && !passkey);
	const [code, setCode] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const nothing = !passkey && providers.length === 0 && !withCode;
	const variant = tone === "danger" ? "destructive" : "default";

	// A wrong one is said here, and the next is typed here.
	const submit = async (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		if (busy || !withCode) return;
		setBusy(true);
		setError(null);
		try {
			await withCode(code);
			answer("confirmed");
		} catch (err) {
			setError(describeError(err, "Couldn't check the code. Try again."));
			setBusy(false);
		}
	};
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
						Your account has nothing to confirm it with: no passkey, and no linked account that
						still signs in here.
					</p>
				)}
			</div>
			{typing && (
				<form onSubmit={(e) => void submit(e)} className="mt-4 space-y-3">
					<AppCodeField value={code} onChange={setCode} />
					{error && (
						<p role="alert" className="text-[12.5px] font-medium text-destructive-ink">
							{error}
						</p>
					)}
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
						{verb} a code
					</Button>
				)}
				{providers.map((way) => (
					<Button
						key={way.id}
						type="button"
						size="sm"
						variant={passkey || withCode ? "secondary" : variant}
						onClick={() => answer(way)}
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
