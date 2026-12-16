import { useRef, useState } from "react";
import { Button, Dialog } from "@/shared/ui";
import { getCurrentUser, startSsoConfirm, type WayIn, type WayInAct } from "../api/authApi";
import { comeBackHere } from "../lib/comeBackHere";

export interface Confirmation {
	title: string;
	/** What is about to happen, and why it asks. */
	detail: string;
	/** When it takes effect, in a paragraph of its own. */
	when?: string;
	/** Goes before "my passkey" and before the provider's name. */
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
}

/**
 * The person asked to confirm it's them, with whatever their account can do that
 * with: a passkey, here and now, or an account linked at a provider, for which
 * the browser leaves and comes back to this page (`pages/sso-callback`).
 *
 * `confirmYou` answers true when they chose the passkey, which the caller then
 * asks for, and false when there is nothing more to do: they said no, or the
 * browser is on its way out.
 */
export function useConfirmYou() {
	const [asked, setAsked] = useState<Asked | null>(null);
	const resolver = useRef<((choice: "passkey" | WayIn | null) => void) | null>(null);

	const answer = (choice: "passkey" | WayIn | null) => {
		resolver.current?.(choice);
		resolver.current = null;
		setAsked(null);
	};

	const confirmYou = async (confirmation: Confirmation): Promise<boolean> => {
		// Where it can't be read, the passkey is offered: the API says if there is none.
		const ways = await getCurrentUser()
			.then((user) => user.ways_in.filter((way) => way.confirms))
			.catch(() => null);
		const choice = await new Promise<"passkey" | WayIn | null>((resolve) => {
			resolver.current?.(null);
			resolver.current = resolve;
			setAsked({
				...confirmation,
				passkey: ways === null || ways.some((way) => way.kind === "passkey"),
				providers: ways?.filter((way) => way.kind === "provider") ?? [],
			});
		});
		if (choice === null || choice === "passkey") return choice === "passkey";
		confirmation.beforeLeaving?.();
		await comeBackHere(() => startSsoConfirm(choice.id, confirmation.act));
		return false;
	};

	return {
		confirmYou,
		confirmYouDialog: asked && <ConfirmYou asked={asked} answer={answer} />,
	};
}

function ConfirmYou({
	asked,
	answer,
}: {
	asked: Asked;
	answer: (choice: "passkey" | WayIn | null) => void;
}) {
	const {
		title,
		detail,
		when,
		verb = "Use",
		cancelLabel = "Cancel",
		tone,
		passkey,
		providers,
	} = asked;
	const nothing = !passkey && providers.length === 0;
	const variant = tone === "danger" ? "destructive" : "default";
	return (
		<Dialog
			open
			onClose={() => answer(null)}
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
			<div className="flex flex-wrap justify-end gap-2.5 mt-[18px]">
				<Button type="button" variant="secondary" size="sm" onClick={() => answer(null)}>
					{nothing ? "Close" : cancelLabel}
				</Button>
				{providers.map((way) => (
					<Button
						key={way.id}
						type="button"
						size="sm"
						variant={passkey ? "secondary" : variant}
						onClick={() => answer(way)}
					>
						{verb} {providerName(way)}
					</Button>
				))}
				{passkey && (
					<Button type="button" size="sm" variant={variant} onClick={() => answer("passkey")}>
						{verb} my passkey
					</Button>
				)}
			</div>
		</Dialog>
	);
}

const providerName = (way: WayIn) => way.provider_name ?? way.id;
