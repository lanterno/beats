import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { claimSignIn } from "../api/authApi";
import { accountNameQuery, waysInChanged } from "../api/queries";
import type { FirstSignInWaiting } from "../lib/firstSignIn";
import { hasCode, wasRefused } from "../lib/refused";
import { rememberOwnLink } from "../lib/told";
import { Alert } from "./Alert";
import { LEAD, TITLE } from "./styles";
import { WhoCame } from "./WhoCame";

/**
 * The account at the provider, linked to the one they have signed in to since: on this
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
	const provider = asked.provider_name;

	const link = async () => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			await claimSignIn(asked.ticket);
			// Before the account is read again, which the notice of a new one reads too.
			await rememberOwnLink(asked.provider);
			await waysInChanged(cache);
			onDone(true);
		} catch (err) {
			if (hasCode(err, ["REAUTH_REQUIRED", "SIGN_UP_OVER"]))
				setOver("That took too long. You can link it in Settings, under Security.");
			else if (hasCode(err, ["SSO_ALREADY_LINKED", "SSO_PROVIDER_LINKED", "SSO_LINK_FAILED"]))
				setOver(describeError(err, "It can't be linked."));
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
				Let this {provider} account open your {APP_NAME} account?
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
				From then on, signing in to {provider} signs you in here too.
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
					{busy ? "One moment..." : "Link it"}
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
