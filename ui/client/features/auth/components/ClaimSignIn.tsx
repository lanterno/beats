import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { claimAddress, claimSignIn } from "../api/authApi";
import { accountNameQuery, waysInChanged } from "../api/queries";
import type { FirstSignInWaiting } from "../lib/firstSignIn";
import { hasCode, wasRefused } from "../lib/refused";
import { rememberOwn, rememberOwnLink } from "../lib/told";
import { Alert } from "./Alert";
import { LEAD, TITLE } from "./styles";
import { WhoCame } from "./WhoCame";

const TOO_LONG = ["REAUTH_REQUIRED", "SIGN_UP_OVER"];
/** Nothing here changes these. */
const REFUSED = [
	"SSO_ALREADY_LINKED",
	"SSO_PROVIDER_LINKED",
	"SSO_LINK_FAILED",
	"ADDRESS_ON_ACCOUNT",
	"TOO_MANY_ADDRESSES",
	"EMAIL_SIGN_IN_OFF",
];

/**
 * The account at the provider, or the address, linked to the one they have signed in to since: on this
 * press and never before it, with both named, since either may be somebody else's.
 */
export function ClaimSignIn({
	asked,
	onDone,
}: {
	asked: FirstSignInWaiting;
	/** On to the app, with it linked or not. */
	onDone: (linked: boolean) => void;
}) {
	const cache = useQueryClient();
	const { data: account, isError, refetch } = useQuery(accountNameQuery());
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	/** Why it can't be done from here. */
	const [over, setOver] = useState<string | null>(null);
	const { provider: from, provider_name: provider } = asked;

	const link = async () => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			// Remembered before the account is read again, which the notice of a new one reads too.
			if (from === null) {
				const { proved_at, signs_in_since } = await claimAddress(asked.ticket);
				for (const at of new Set([proved_at, signs_in_since])) rememberOwn("address", at);
			} else {
				await claimSignIn(asked.ticket);
				await rememberOwnLink(from);
			}
			await waysInChanged(cache);
			onDone(true);
		} catch (err) {
			if (hasCode(err, TOO_LONG))
				setOver(
					`That took too long. You can ${from === null ? "add" : "link"} it in Settings, under Security.`,
				);
			else if (hasCode(err, REFUSED)) setOver(describeError(err, "It can't be linked."));
			else
				setError(
					wasRefused(err)
						? describeError(err, "That did not work. Try again.")
						: "The answer got lost. Try again.",
				);
		} finally {
			setBusy(false);
		}
	};

	if (over !== null) {
		return (
			<div className="space-y-6 text-center" role="status">
				<p
					ref={takeFocus}
					tabIndex={-1}
					className="outline-hidden text-sm font-medium text-foreground"
				>
					{over}
				</p>
				<Button onClick={() => onDone(false)}>Go on to {APP_NAME}</Button>
			</div>
		);
	}

	return (
		<div className="space-y-6">
			<h1 ref={takeFocus} tabIndex={-1} className={TITLE}>
				Let this {from === null ? "address" : `${provider} account`} open your {APP_NAME} account?
			</h1>
			<Alert why={error} />
			<div className="space-y-2">
				<WhoCame asked={asked} />
				{account && (
					<div className="rounded-xl bg-secondary px-4 py-3">
						<p className={LEAD}>{APP_NAME}</p>
						<p className="text-sm font-bold text-foreground break-words">{account}</p>
					</div>
				)}
				{isError && (
					<p className={LEAD}>
						Your account couldn't be read, so we can't show which one this is.{" "}
						<button type="button" className="font-bold underline" onClick={() => void refetch()}>
							Try again
						</button>
					</p>
				)}
			</div>
			<p className="text-sm text-muted-foreground text-center">
				{from === null
					? "From then on a code sent to it signs you in. Anyone who can read its mail could get in too, and that includes an employer or a school that gave you the address."
					: `From then on, signing in to ${provider} signs you in here too.`}
			</p>
			<div className="space-y-2">
				<Button
					variant="outline"
					className="w-full"
					size="lg"
					// Not before they can see what to.
					disabled={busy || !account}
					onClick={() => void link()}
				>
					{busy ? "One moment..." : from === null ? "Let it sign me in" : "Link it"}
				</Button>
				<Button
					variant="ghost"
					className="w-full"
					size="lg"
					disabled={busy}
					onClick={() => onDone(false)}
				>
					Not now
				</Button>
			</div>
		</div>
	);
}
