import { browserSupportsWebAuthn } from "@simplewebauthn/browser";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Smartphone } from "lucide-react";
import { useEffect, useState } from "react";
import { describeError } from "@/shared/api";
import { takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { type AppSetup, addPasskey, startAppSetup } from "../api/authApi";
import { accountNameQuery, secondFactorQuery, waysInChanged } from "../api/queries";
import { needsFreshSignIn } from "../lib/freshSignIn";
import { passkeyNotAdded } from "../lib/passkeyNotAdded";
import { rememberOwnPasskey } from "../lib/told";
import { Alert } from "./Alert";
import { AppSetUp } from "./AppSetUp";
import { RecoveryCodes } from "./RecoveryCodes";
import { TITLE } from "./styles";

/**
 * What an account made through a provider or an address is offered once, while the sign-in is recent
 * enough to add it: a way in of its own, since losing the only one is losing the
 * account, and a second step for the one it has.
 */
export function NewAccountOffer({
	provider,
	onDone,
}: {
	/** What it is called. Null where the account was made with an address. */
	provider: string | null;
	onDone: () => void;
}) {
	const cache = useQueryClient();
	const [hasPasskeys] = useState(browserSupportsWebAuthn);
	const { data: name } = useQuery(accountNameQuery());
	const { data: app, isPending } = useQuery(secondFactorQuery());
	const [setup, setSetup] = useState<AppSetup | null>(null);
	const [codes, setCodes] = useState<string[] | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	const hasApp = app?.offered === true && app.on_since === null;
	const nothing = !hasPasskeys && !isPending && !hasApp && !setup && !codes;
	// biome-ignore lint/correctness/useExhaustiveDependencies: once there is nothing to offer
	useEffect(() => {
		if (nothing) onDone();
	}, [nothing]);

	const attempt = async (what: () => Promise<void>, describe: (err: unknown) => string) => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			await what();
		} catch (err) {
			setError(
				needsFreshSignIn(err)
					? "That took too long. You can do it in Settings, under Security."
					: describe(err),
			);
		} finally {
			setBusy(false);
		}
	};

	const makePasskey = () =>
		attempt(async () => {
			const added = await addPasskey();
			// Before the list is read again, which the notice of a new one reads too.
			await rememberOwnPasskey(added);
			await waysInChanged(cache);
			onDone();
		}, passkeyNotAdded);
	const setUpApp = () =>
		attempt(
			async () => setSetup(await startAppSetup()),
			(err) => describeError(err, "That did not work. Try again."),
		);

	if (codes) return <RecoveryCodes codes={codes} onDone={() => setCodes(null)} />;
	if (setup) {
		return (
			<div className="space-y-6">
				<h1 ref={takeFocus} tabIndex={-1} className={TITLE}>
					Set up an authenticator app
				</h1>
				<AppSetUp
					setup={setup}
					onCodes={(made) => {
						setCodes(made);
						setSetup(null);
					}}
					onOver={(why) => {
						setSetup(null);
						setError(why);
					}}
					onCancel={() => setSetup(null)}
				/>
			</div>
		);
	}
	if (!hasPasskeys && !hasApp) {
		return <p className="text-center text-muted-foreground">Loading...</p>;
	}

	return (
		<div className="space-y-6">
			<h1 ref={takeFocus} tabIndex={-1} className={TITLE}>
				Your account is ready
			</h1>
			<Alert why={error} />
			<div className="space-y-2 text-sm text-muted-foreground text-center">
				{name && (
					<p>
						You're signed in as{" "}
						<span className="text-foreground font-medium break-words">{name}</span>.
					</p>
				)}
				<p>
					{provider === null
						? "A code sent to your email is the only way into it. If you lose that mailbox, nobody can let you back in."
						: `Your ${provider} account is the only way into it. If you lose that, nobody can let you back in.`}
					{hasPasskeys && " A passkey on this device is another way."}
				</p>
			</div>
			<div className="space-y-2">
				{hasPasskeys && (
					<Button className="w-full" size="lg" disabled={busy} onClick={() => void makePasskey()}>
						<KeyRound size={16} />
						Add a passkey
					</Button>
				)}
				{hasApp && (
					<Button
						variant="outline"
						className="w-full"
						size="lg"
						disabled={busy}
						onClick={() => void setUpApp()}
					>
						<Smartphone size={16} />
						Set up an authenticator app
					</Button>
				)}
				<Button variant="ghost" className="w-full" size="lg" disabled={busy} onClick={onDone}>
					Not now
				</Button>
			</div>
			<p className="text-xs text-muted-foreground text-center">
				You can do this in Settings later too, under Security.
			</p>
		</div>
	);
}
