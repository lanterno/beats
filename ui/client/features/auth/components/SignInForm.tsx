import {
	browserSupportsWebAuthn,
	startAuthentication,
	startRegistration,
} from "@simplewebauthn/browser";
import { KeyRound } from "lucide-react";
import { type SyntheticEvent, useCallback, useEffect, useState } from "react";
import { describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import {
	confirmSignUp,
	forgetPasskey,
	getEmailDoor,
	getLoginOptions,
	getSsoProviders,
	type RegisterStartResponse,
	registerStart,
	type SSOProvider,
	signUpOptions,
	startSsoSignIn,
	verifyLogin,
	verifyRegistration,
} from "../api/authApi";
import { begin } from "../lib/begin";
import type { CodeWaiting } from "../lib/codeWaiting";
import { deviceName } from "../lib/deviceName";
import { type FirstSignInWaiting, whoCame } from "../lib/firstSignIn";
import { hasCode, wasRefused } from "../lib/refused";
import { forgetSignUp, keepSignUp, type SignUpWaiting, signUpWaiting } from "../lib/signUpWaiting";
import { stayWanted, wantToStay } from "../lib/stayWanted";
import { rememberSignUp } from "../lib/told";
import { Alert } from "./Alert";
import { CodeEntry } from "./CodeEntry";
import { EmailField } from "./EmailField";
import { ProviderMark } from "./ProviderMark";
import { FIELD, LABEL, LINKISH_QUIET, TITLE } from "./styles";

type AuthMode = "register-email" | "register-code" | "register-passkey" | "login";

const HEADLINE: Record<AuthMode, string> = {
	"register-email": "Create your account",
	"register-code": "Confirm your email",
	"register-passkey": "Set up your passkey",
	login: `Sign in to ${APP_NAME}`,
};

/**
 * A provider's button, in one of the three colourings Google's sign-in guidelines allow
 * behind its "G": their neutral pill by day (#F2F2F2, no rule, a borderless pill like the
 * rest of the card) and their dark one at dusk (#131314, a #8E918F rule). The label is
 * medium at 14/20 as theirs is, in our face rather than Google Sans, and the mark 20 px
 * with 10 px after it. Every provider's is the same, so none stands out from the others.
 */
const PROVIDER =
	"w-full gap-2.5 font-medium [&_svg]:size-5 bg-[#F2F2F2] text-[#1F1F1F] hover:bg-[#E6E6E6] in-data-[theme=dusk]:border in-data-[theme=dusk]:border-[#8E918F] in-data-[theme=dusk]:bg-[#131314] in-data-[theme=dusk]:text-[#E3E3E3] in-data-[theme=dusk]:hover:bg-[#202124]";

const NO_PASSKEYS_HERE =
	"This browser can't use passkeys. To sign in with one, use a current Chrome, Firefox, Safari or Edge.";

/** The browser is fine: it has passkeys only on https, and on localhost. */
const NO_PASSKEYS_AT_THIS_ADDRESS =
	"Passkeys need a secure address: https with a host name, or localhost on the computer that runs this. Open this page at one to sign in with a passkey.";

const NO_PASSKEY_USED = "No passkey was used.";

/** The address is somebody's account already, so what is left is to sign in to it. */
const TO_SIGN_IN = ["ADDRESS_ON_ACCOUNT", "SIGN_UP_DONE"];

/** Where the form opens: a sign-up that waits for its code goes on where it was. */
function start(at: "login" | "register-email") {
	const kept = at === "register-email" ? signUpWaiting() : null;
	const mode: AuthMode = kept ? (kept.confirmed ? "register-passkey" : "register-code") : at;
	return { kept, mode };
}

/**
 * Signing in, and signing up with a passkey, as the page at `/sign-in` shows them.
 * The page sees the session begin and says where to next, and takes the code sent to an
 * address (`EmailSignIn`); a provider's way back is `/auth/callback` (SsoCallback).
 *
 * With `claiming` it is for somebody who has an account and came with a sign-in that is
 * not linked to it yet: they sign in to it first, and make no other.
 */
export function SignInForm({
	initialMode = "login",
	why = null,
	claiming,
	onBack,
	onCode,
	takesPlace = false,
}: {
	initialMode?: "login" | "register-email";
	/** What ended the last try, if something did. */
	why?: string | null;
	claiming?: FirstSignInWaiting;
	/** Back to what they were asked, where they are claiming. */
	onBack?: () => void;
	/** A code went to the address they want to sign in with. */
	onCode: (waiting: CodeWaiting) => void;
	/** Whether something else was here before it, so that its heading takes the focus. */
	takesPlace?: boolean;
}) {
	const [opened] = useState(() => start(initialMode));
	const [mode, setMode] = useState<AuthMode>(opened.mode);
	const [error, setError] = useState<string | null>(why);
	const [isProcessing, setIsProcessing] = useState(false);
	const [hasPasskeys] = useState(browserSupportsWebAuthn);

	const [email, setEmail] = useState(opened.kept?.email ?? "");
	const [displayName, setDisplayName] = useState(opened.kept?.displayName ?? "");
	const [registrationOptions, setRegistrationOptions] = useState<RegisterStartResponse | null>(
		null,
	);
	// A sign-up whose address is confirmed by a code, and then its options are asked
	// for as the passkey is made; none where no mail is sent.
	const [waiting, setWaiting] = useState<SignUpWaiting | null>(opened.kept);

	// Those that can't be read are said: somebody whose only way in is one of them has to
	// hear that, not find no button.
	const [offered, setOffered] = useState<SSOProvider[]>([]);
	const [byEmail, setByEmail] = useState(false);
	const [lost, setLost] = useState(false);

	const loadOthers = useCallback(() => {
		setLost(false);
		getSsoProviders()
			.then(setOffered)
			.catch(() => setLost(true));
		getEmailDoor()
			.then(setByEmail)
			.catch(() => setLost(true));
	}, []);
	useEffect(loadOthers, [loadOthers]);

	// A browser that brings the page back as it was left for a provider brings the
	// buttons back as they were too, out of use.
	useEffect(() => {
		const onShow = (e: PageTransitionEvent) => {
			if (e.persisted) setIsProcessing(false);
		};
		window.addEventListener("pageshow", onShow);
		return () => window.removeEventListener("pageshow", onShow);
	}, []);

	// Leaves the page.
	const handleSsoClick = async (provider: SSOProvider) => {
		setError(null);
		setIsProcessing(true);
		try {
			await startSsoSignIn(provider.id);
		} catch (err) {
			setError(describeError(err, `Couldn't reach ${provider.name}. Try again shortly.`));
			setIsProcessing(false);
		}
	};

	const openSignUp = () => {
		const { kept, mode } = start("register-email");
		setWaiting(kept);
		setMode(mode);
		setError(null);
		setEmail(kept?.email ?? "");
		setDisplayName(kept?.displayName ?? "");
		setRegistrationOptions(null);
	};

	const keepWaiting = (next: SignUpWaiting | null) => {
		setWaiting(next);
		if (next) keepSignUp(next);
		else forgetSignUp();
	};

	/** Leave the sign-up begun for `to`, whose code and options go with it. */
	const leaveSignUp = (to: "login" | "register-email") => {
		setError(null);
		keepWaiting(null);
		setRegistrationOptions(null);
		setMode(to);
	};

	/** Begin with the address typed, or begin again for another code to it. */
	const startSignUp = async () => {
		setError(null);
		setIsProcessing(true);

		try {
			const result = await registerStart(email, displayName || undefined);
			if ("ticket" in result) {
				const askedAt = Date.now();
				keepWaiting({
					ticket: result.ticket,
					email,
					displayName,
					askedAt,
					resendAt: askedAt + result.resend_in_seconds * 1000,
					confirmed: false,
				});
				setMode("register-code");
			} else {
				keepWaiting(null);
				setRegistrationOptions(result);
				setMode("register-passkey");
			}
		} catch (err) {
			setError(
				waiting && !wasRefused(err)
					? "The answer got lost. If another code comes, it won't work here: send one more."
					: describeError(err, "Failed to start registration. Please try again."),
			);
		} finally {
			setIsProcessing(false);
		}
	};

	const handleEmailSubmit = (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		void startSignUp();
	};

	const handleCode = async (code: string) => {
		if (!waiting) return;
		setError(null);
		setIsProcessing(true);

		try {
			await confirmSignUp(waiting.ticket, code);
			keepWaiting({ ...waiting, confirmed: true });
			setMode("register-passkey");
		} catch (err) {
			if (hasCode(err, TO_SIGN_IN)) leaveSignUp("login");
			setError(describeError(err, "Couldn't check the code. Try again."));
		} finally {
			setIsProcessing(false);
		}
	};

	const handleRegisterPasskey = async () => {
		if (!registrationOptions && !waiting) return;
		setError(null);
		setIsProcessing(true);
		let sent = false;
		let forget = () => {};

		try {
			const started = waiting ? await signUpOptions(waiting.ticket) : registrationOptions;
			if (!started) return;
			const credential = await startRegistration({ optionsJSON: started.options });

			sent = true;
			// With the address confirmed the account keeps its id, and the next
			// passkey takes this one's place. Without, each start is another account.
			if (!waiting) forget = () => forgetPasskey(started.options, credential.id);
			const result = await verifyRegistration(credential, deviceName());

			if (result.verified) {
				// First, and waited for: signing in leaves the page.
				await rememberSignUp(result.token, credential.id);
				begin(result.token);
			} else {
				setError("Registration failed. Please try again.");
			}
		} catch (err) {
			// Only on a refusal: an answer that got lost may have been a yes.
			if (wasRefused(err)) forget();
			// WebAuthn surfaces a user-cancellation as `NotAllowedError`
			// — keep the friendly "cancelled or timed out" copy for that
			// case rather than falling through to the API detail (which
			// is empty here anyway).
			if (err instanceof Error && err.name === "NotAllowedError") {
				setError("Registration was cancelled or timed out.");
			} else if (hasCode(err, TO_SIGN_IN)) {
				leaveSignUp("login");
				setError(describeError(err, "Registration failed. Please try again."));
			} else if (hasCode(err, ["CODE_EXPIRED"])) {
				leaveSignUp("register-email");
				setError(describeError(err, "Registration failed. Please try again."));
			} else if (sent) {
				// Never these options twice. A device keeps one passkey for an
				// account here, so a second would replace the first, which the API
				// may have kept although its answer was lost. With the address
				// confirmed, the next try asks for options first, and hears if the
				// account is there.
				const refused = wasRefused(err);
				if (!waiting) leaveSignUp(refused ? "register-email" : "login");
				const lost = waiting
					? "The answer got lost. Try again."
					: "The answer got lost, so your account may be there already. Try signing in with the passkey you just made.";
				setError(refused ? describeError(err, "Registration failed. Please try again.") : lost);
			} else {
				setError(describeError(err, "Registration failed. Please try again."));
			}
		} finally {
			setIsProcessing(false);
		}
	};

	const handleLogin = async () => {
		setError(null);
		setIsProcessing(true);

		try {
			const { options } = await getLoginOptions();
			const credential = await startAuthentication({ optionsJSON: options });
			const result = await verifyLogin(credential);

			if (result.verified) {
				begin(result.token);
			} else {
				setError("Authentication failed. Please try again.");
			}
		} catch (err) {
			// Same NotAllowedError-as-cancellation rule as register —
			// kept inline rather than extracted because the friendly
			// copy differs: somebody new may have pressed this first.
			if (err instanceof Error && err.name === "NotAllowedError") {
				setError(
					claiming
						? NO_PASSKEY_USED
						: `${NO_PASSKEY_USED} If you have no account yet, create one below.`,
				);
			} else {
				setError(describeError(err, "Authentication failed. Please try again."));
			}
		} finally {
			setIsProcessing(false);
		}
	};

	const signingUp = hasPasskeys && mode !== "login";
	const emailHere = byEmail && !signingUp;

	return (
		<div>
			<h1
				// Another for each step, so that a screen reader says where they are.
				key={mode}
				ref={mode === opened.mode && !takesPlace ? undefined : takeFocus}
				tabIndex={-1}
				className={TITLE}
			>
				{claiming ? "Sign in to the account you have" : HEADLINE[signingUp ? mode : "login"]}
			</h1>

			<div className="mt-7 space-y-6">
				<Alert why={error} />

				{claiming && (
					<p className="text-sm text-muted-foreground text-center">
						{claiming.provider === null
							? "Then we ask before letting"
							: `Then we ask before linking the ${claiming.provider_name} account`}{" "}
						<span className="text-foreground font-medium break-words">{whoCame(claiming)}</span>{" "}
						{claiming.provider === null ? "sign you in to it." : "to it."}
					</p>
				)}

				{!hasPasskeys && (
					<p className="text-sm text-muted-foreground text-center">
						{window.isSecureContext === false ? NO_PASSKEYS_AT_THIS_ADDRESS : NO_PASSKEYS_HERE}
					</p>
				)}

				{hasPasskeys && mode === "login" && (
					<Button
						className="w-full"
						size="lg"
						onClick={() => void handleLogin()}
						disabled={isProcessing}
					>
						<KeyRound size={16} />
						{isProcessing ? "One moment..." : "Continue with a passkey"}
					</Button>
				)}

				{signingUp && mode === "register-email" && (
					<form onSubmit={handleEmailSubmit} className="space-y-4">
						<div>
							<label htmlFor="auth-email" className={LABEL}>
								Email
							</label>
							<input
								id="auth-email"
								type="email"
								autoComplete="email"
								required
								value={email}
								onChange={(e) => setEmail(e.target.value)}
								placeholder="you@example.com"
								className={FIELD}
								autoFocus
							/>
						</div>
						<div>
							<label htmlFor="auth-displayName" className={LABEL}>
								Display name{" "}
								<span className="normal-case tracking-normal font-medium">(optional)</span>
							</label>
							<input
								id="auth-displayName"
								type="text"
								autoComplete="name"
								value={displayName}
								onChange={(e) => setDisplayName(e.target.value)}
								placeholder="Your name"
								maxLength={100}
								className={FIELD}
							/>
						</div>
						<Button type="submit" className="w-full" size="lg" disabled={isProcessing || !email}>
							{isProcessing ? "One moment..." : "Continue"}
						</Button>
					</form>
				)}

				{/* The code sent to the address. */}
				{signingUp && mode === "register-code" && waiting && (
					<CodeEntry
						// Empty for each new code.
						key={waiting.ticket}
						sentTo={waiting.email}
						resendAt={waiting.resendAt}
						busy={isProcessing}
						onCode={(code) => void handleCode(code)}
						onResend={() => void startSignUp()}
						onLeave={() => leaveSignUp("register-email")}
						leaveLabel="Use another address"
					/>
				)}

				{signingUp && mode === "register-passkey" && (
					<div className="space-y-4">
						<p className="text-sm text-muted-foreground text-center">
							One more step for{" "}
							<span className="text-foreground font-medium break-words">{email}</span>: a passkey to
							sign in with.
						</p>
						<Button
							className="w-full"
							size="lg"
							onClick={() => void handleRegisterPasskey()}
							disabled={isProcessing}
						>
							{isProcessing ? "Setting up..." : "Set up a passkey"}
						</Button>
						<p className="text-xs text-muted-foreground text-center">
							Your device asks for your face, fingerprint or PIN, and keeps it to itself.
						</p>
					</div>
				)}

				{/* The providers and the code by email stand beside the passkey, never in
				    place of it, and only those that the deployment has set up. */}
				{(mode === "login" || mode === "register-email") && (offered.length > 0 || emailHere) && (
					<>
						{hasPasskeys && (
							<div className="flex items-center gap-3">
								<span className="h-px flex-1 bg-border" />
								<span className="text-[10.5px] font-bold text-muted-foreground uppercase tracking-[0.14em]">
									or
								</span>
								<span className="h-px flex-1 bg-border" />
							</div>
						)}
						<div className="space-y-2">
							{offered.map((provider) => (
								<Button
									key={provider.id}
									type="button"
									variant="outline"
									className={PROVIDER}
									size="lg"
									onClick={() => void handleSsoClick(provider)}
									disabled={isProcessing}
								>
									<ProviderMark id={provider.id} />
									{provider.id === claiming?.provider
										? `Use another ${provider.name} account`
										: `Continue with ${provider.name}`}
								</Button>
							))}
						</div>
						{emailHere && (
							<EmailField
								disabled={isProcessing}
								// Where the foot of the card offers an account, it says this.
								note={claiming || hasPasskeys ? undefined : "New here? A code works for that too."}
								onBusy={setIsProcessing}
								onCode={onCode}
								onFailed={setError}
							/>
						)}
					</>
				)}
				{(mode === "login" || mode === "register-email") && <StayBox />}
				{lost && (
					<p className="text-sm text-muted-foreground text-center">
						Any other ways to sign in couldn't be loaded.{" "}
						<button type="button" className={LINKISH_QUIET} onClick={loadOthers}>
							Try again
						</button>
					</p>
				)}

				{claiming && (
					<p className="pt-5 border-t border-border text-center">
						<button
							type="button"
							className={LINKISH_QUIET}
							onClick={onBack}
							disabled={isProcessing}
						>
							Back
						</button>
					</p>
				)}
				{hasPasskeys && !claiming && (
					<p className="pt-5 border-t border-border text-center text-[12.5px] text-muted-foreground">
						{signingUp ? "Have an account already? " : "No account yet? "}
						<button
							type="button"
							className={LINKISH_QUIET}
							onClick={signingUp ? () => leaveSignUp("login") : openSignUp}
							disabled={isProcessing}
						>
							{signingUp ? "Sign in" : "Create an account"}
						</button>
					</p>
				)}
			</div>
		</div>
	);
}

/** Asked before any of the ways in, and good for each of them. Never ticked for anybody. */
function StayBox() {
	const [stay, setStay] = useState(stayWanted);
	return (
		<div className="flex items-start justify-center gap-2 text-[12.5px]">
			<input
				id="stay-signed-in"
				type="checkbox"
				checked={stay}
				onChange={(e) => {
					setStay(e.target.checked);
					wantToStay(e.target.checked);
				}}
				aria-describedby="stay-signed-in-note"
				className="mt-0.5 size-3.5 rounded accent-accent"
			/>
			<div>
				<label htmlFor="stay-signed-in" className="font-medium text-foreground">
					Stay signed in on this device
				</label>
				<p id="stay-signed-in-note" className="text-muted-foreground">
					For 30 days. Not on a shared device.
				</p>
			</div>
		</div>
	);
}
