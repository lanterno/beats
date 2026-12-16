import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Smartphone } from "lucide-react";
import { type SyntheticEvent, useState } from "react";
import { toast } from "sonner";
import {
	AppCodeField,
	AppSetUp,
	Failure,
	newRecoveryCodes,
	RecoveryCodes,
	type SecondFactorInfo,
	secondFactorQuery,
	startAppSetup,
	useAttempt,
	useFreshSignIn,
	useWayInActs,
	waysInChanged,
	waysInQuery,
} from "@/features/auth";
import { ApiError, describeError } from "@/shared/api";
import { formatDate } from "@/shared/lib";
import { Button, Chip, Panel } from "@/shared/ui";
import { CHIP_BUTTON, HEADING, HEADING_ICON, LEAD, LINKISH } from "./styles";

/** So few that it is time for new ones. */
const FEW = 3;

/**
 * The authenticator app: turned on, its recovery codes, turned off
 * (docs/account-controls.md § The authenticator app). Not there where the account
 * has nothing to sign in with that would ask for its code, nor with an API from
 * before there was one.
 */
export function AuthenticatorSection() {
	const { data: app } = useQuery({ ...secondFactorQuery(), staleTime: 0 });
	// Here and nowhere else, and before anything: they are shown once, while the
	// account is read again and says the app is on.
	const [codes, setCodes] = useState<string[] | null>(null);
	if (!codes && !app?.on_since && !app?.offered) return null;
	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<Smartphone className={HEADING_ICON} />
				Authenticator app
			</h2>
			<Panel padding="p-5" className="space-y-3">
				{codes && <RecoveryCodes codes={codes} onDone={() => setCodes(null)} />}
				{!codes && app?.on_since && <On app={app} since={app.on_since} onCodes={setCodes} />}
				{!codes && app && !app.on_since && <Off onCodes={setCodes} />}
			</Panel>
		</section>
	);
}

type Made = (codes: string[]) => void;

function Off({ onCodes }: { onCodes: Made }) {
	const [setup, setSetup] = useState<Awaited<ReturnType<typeof startAppSetup>> | null>(null);
	const [over, setOver] = useState<string | null>(null);
	const { busy, error, attempt } = useAttempt();
	const fresh = useFreshSignIn(
		"From then on, signing in with a linked account asks for a code from this app, so turning it on needs a recent sign-in.",
	);

	const start = () => {
		setOver(null);
		return attempt(async () => setSetup(await fresh.freshly(startAppSetup)));
	};

	return (
		<>
			<p className={LEAD}>
				With an authenticator app on your phone, signing in with a linked account also asks for the
				code it shows. A passkey asks for none: it is as strong on its own.
			</p>
			{setup ? (
				<AppSetUp
					setup={setup}
					onCodes={onCodes}
					onOver={(why) => {
						setSetup(null);
						setOver(why);
					}}
					onCancel={() => setSetup(null)}
				/>
			) : (
				<>
					<Failure why={error ?? over} />
					<button
						type="button"
						onClick={() => void start()}
						disabled={busy}
						className={CHIP_BUTTON}
					>
						{busy ? "One moment..." : "Set it up"}
					</button>
				</>
			)}
			{fresh.confirmDialog}
		</>
	);
}

function On({ app, since, onCodes }: { app: SecondFactorInfo; since: string; onCodes: Made }) {
	const cache = useQueryClient();
	const { data: ways = [] } = useQuery({ ...waysInQuery(), staleTime: 0 });
	const { acting, turnOffApp, keepApp, actsDialog } = useWayInActs();
	const [renewing, setRenewing] = useState(false);
	const [code, setCode] = useState("");
	const { busy, error, attempt } = useAttempt();
	const left = app.recovery_codes_left;

	const renew = (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		void attempt(async () => {
			try {
				onCodes(await newRecoveryCodes(code));
			} catch (err) {
				// Turned off elsewhere: what is on screen goes, rather than refuse every code.
				if (!(err instanceof ApiError && err.code === "NO_SECOND_FACTOR")) throw err;
				toast.error(describeError(err, "No authenticator app is on."));
			}
			await waysInChanged(cache);
		});
	};

	return (
		<>
			<p className={LEAD}>
				On since {formatDate(since)}. Signing in with a linked account asks for a code from it; a
				passkey asks for none.
			</p>
			{app.goes_at && (
				<p className="flex items-center gap-2 text-[12.5px] font-bold text-destructive-ink">
					Goes off on {formatDate(app.goes_at)}
					<button
						type="button"
						onClick={() => void keepApp()}
						aria-disabled={acting !== null}
						className={LINKISH}
					>
						Keep it
					</button>
				</p>
			)}
			<p>
				<Chip tone={left <= FEW ? "warn" : "wait"}>
					{left === 1 ? "1 recovery code left" : `${left || "No"} recovery codes left`}
				</Chip>
			</p>
			{renewing ? (
				<form onSubmit={renew} className="max-w-sm space-y-3">
					<p className={LEAD}>The new codes take the place of the old ones, which stop working.</p>
					<AppCodeField value={code} onChange={setCode} />
					<Failure why={error} />
					<div className="flex gap-2">
						<Button type="submit" size="sm" disabled={busy || !code.trim()}>
							{busy ? "One moment..." : "Make new codes"}
						</Button>
						<Button
							type="button"
							variant="secondary"
							size="sm"
							onClick={() => setRenewing(false)}
							disabled={busy}
						>
							Cancel
						</Button>
					</div>
				</form>
			) : (
				<div className="flex flex-wrap gap-2">
					<button type="button" onClick={() => setRenewing(true)} className={CHIP_BUTTON}>
						New recovery codes
					</button>
					<button
						type="button"
						onClick={() => void turnOffApp(app, ways)}
						aria-disabled={acting !== null}
						className={CHIP_BUTTON}
					>
						Turn it off
					</button>
				</div>
			)}
			{actsDialog}
		</>
	);
}
