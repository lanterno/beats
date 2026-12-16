import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Smartphone } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { type SyntheticEvent, useState } from "react";
import { toast } from "sonner";
import {
	AppCodeField,
	CodeField,
	newRecoveryCodes,
	rememberOwnApp,
	type SecondFactorInfo,
	secondFactorQuery,
	startAppSetup,
	turnOnApp,
	useFreshSignIn,
	useWayInActs,
	waysInChanged,
	waysInQuery,
} from "@/features/auth";
import { ApiError, describeError } from "@/shared/api";
import { formatDate } from "@/shared/lib";
import { Button, Chip, Panel } from "@/shared/ui";
import { CodeBlock } from "./CodeBlock";
import { RecoveryCodes } from "./RecoveryCodes";
import { CHIP_BUTTON, HEADING, HEADING_ICON, LEAD, LINKISH } from "./styles";

/** So few that it is time for new ones. */
const FEW = 3;
/** After which there is no code to try again with this secret. */
const OVER = ["SETUP_EXPIRED", "SECOND_FACTOR_ON"];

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
	const cache = useQueryClient();
	// The secret is in this state alone: a reload begins again with another.
	const [setup, setSetup] = useState<Awaited<ReturnType<typeof startAppSetup>> | null>(null);
	const { busy, error, attempt } = useAttempt();
	const fresh = useFreshSignIn(
		"From then on, signing in with a linked account asks for a code from this app, so turning it on needs a recent sign-in.",
	);

	const start = () => attempt(async () => setSetup(await fresh.freshly(startAppSetup)));
	const turnOn = (code: string) =>
		attempt(async () => {
			if (!setup) return;
			try {
				onCodes(await turnOnApp(setup.setup, code));
			} catch (err) {
				if (err instanceof ApiError && OVER.includes(err.code ?? "")) {
					setSetup(null);
					await waysInChanged(cache);
				}
				throw err;
			}
			// Before the account is read again, which the notice of a new one reads too.
			await rememberOwnApp();
			await waysInChanged(cache);
		});

	return (
		<>
			<p className={LEAD}>
				With an authenticator app on your phone, signing in with a linked account also asks for the
				code it shows. A passkey asks for none: it is as strong on its own.
			</p>
			{setup ? (
				<SetUp
					setup={setup}
					busy={busy}
					error={error}
					onCode={(code) => void turnOn(code)}
					onCancel={() => setSetup(null)}
				/>
			) : (
				<>
					<Failure why={error} />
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

function SetUp({
	setup,
	busy,
	error,
	onCode,
	onCancel,
}: {
	setup: { secret: string; uri: string };
	busy: boolean;
	error: string | null;
	onCode: (code: string) => void;
	onCancel: () => void;
}) {
	const [code, setCode] = useState("");
	const submit = (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		onCode(code);
	};
	return (
		<div className="flex flex-col gap-5 sm:flex-row">
			{/* Dark on white in both hours: not every app reads an inverted code. */}
			<div className="shrink-0 self-start rounded-2xl bg-white p-1">
				<QRCodeSVG
					value={setup.uri}
					size={168}
					level="M"
					marginSize={4}
					bgColor="#ffffff"
					fgColor="#000000"
					title="QR code for your authenticator app"
				/>
			</div>
			<div className="min-w-0 flex-1 space-y-3">
				<p className={LEAD}>
					Scan this with the app, or{" "}
					<a href={setup.uri} className={LINKISH}>
						open it in the app
					</a>{" "}
					if it is on this device.
				</p>
				<CodeBlock
					label="Or give the app this key"
					code={setup.secret.replace(/(.{4})(?=.)/g, "$1 ")}
				/>
				<form onSubmit={submit} className="space-y-3">
					<CodeField label="Code the app shows" value={code} onChange={setCode} />
					<Failure why={error} />
					<p className={LEAD}>
						Turning it on signs you out everywhere else. Your assistants stay connected.
					</p>
					<div className="flex gap-2">
						<Button type="submit" size="sm" disabled={busy || !code.trim()}>
							{busy ? "One moment..." : "Turn it on"}
						</Button>
						<Button type="button" variant="secondary" size="sm" onClick={onCancel} disabled={busy}>
							Cancel
						</Button>
					</div>
				</form>
			</div>
		</div>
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

/** One call at a time, with what went wrong kept to be shown beside it. */
function useAttempt() {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const attempt = async (what: () => Promise<unknown>) => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			await what();
		} catch (err) {
			setError(describeError(err, "That did not work. Try again."));
		} finally {
			setBusy(false);
		}
	};
	return { busy, error, attempt };
}

function Failure({ why }: { why: string | null }) {
	if (!why) return null;
	return (
		<p role="alert" className="text-[12.5px] font-medium text-destructive-ink">
			{why}
		</p>
	);
}
