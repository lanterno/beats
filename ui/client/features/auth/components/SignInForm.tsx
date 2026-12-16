import {
	browserSupportsWebAuthn,
	startAuthentication,
	startRegistration,
} from "@simplewebauthn/browser";
import { KeyRound } from "lucide-react";
import { type SyntheticEvent, useCallback, useEffect, useState } from "react";
import { ApiError, describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import {
	confirmSignUp,
	getCurrentUser,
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
import { deviceName } from "../lib/deviceName";
import { forgetSecondStep } from "../lib/secondStepWaiting";
import { forgetSignUp, keepSignUp, type SignUpWaiting, signUpWaiting } from "../lib/signUpWaiting";
import { rememberSignUp } from "../lib/told";
import { setSessionToken, setUser } from "../stores/authStore";
import { CodeEntry } from "./CodeEntry";
import { LINKISH_QUIET } from "./styles";

const LABEL =
	"block font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground mb-[5px]";
const FIELD =
	"w-full rounded-xl bg-secondary py-2.5 px-3 text-foreground placeholder:text-muted-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent";

type AuthMode = "register-email" | "register-code" | "register-passkey" | "login";

const HEADLINE: Record<AuthMode, string> = {
	"register-email": "Create your account",
	"register-code": "Confirm your email",
	"register-passkey": "Set up your passkey",
	login: `Sign in to ${APP_NAME}`,
};

const NO_PASSKEYS_HERE =
	"This browser can't use passkeys. To sign in with one, use a current Chrome, Firefox, Safari or Edge.";

const NO_PASSKEY_USED = "No passkey was used. If you have no account yet, create one below.";

/** The address is somebody's account already, so what is left is to sign in to it. */
const TO_SIGN_IN = ["ADDRESS_ON_ACCOUNT", "SIGN_UP_DONE"];

/** The API said no, as against an answer that never came or a fault of its own. */
const wasRefused = (err: unknown) => err instanceof ApiError && err.statusCode < 500;

const hasCode = (err: unknown, codes: string[]) =>
	err instanceof ApiError && err.code !== undefined && codes.includes(err.code);

/** Where the form opens: a sign-up that waits for its code goes on where it was. */
function start(at: "login" | "register-email") {
	const kept = at === "register-email" ? signUpWaiting() : null;
	const mode: AuthMode = kept ? (kept.confirmed ? "register-passkey" : "register-code") : at;
	return { kept, mode };
}

/**
 * Signing in, and signing up with a passkey, as the page at `/sign-in` shows them.
 * The page sees the session begin and says where to next; a provider's way back
 * is `/auth/callback` (SsoCallback).
 */
export function SignInForm({
	initialMode = "login",
}: {
	initialMode?: "login" | "register-email";
}) {
	const [opened] = useState(() => start(initialMode));
	const [mode, setMode] = useState<AuthMode>(opened.mode);
	const [error, setError] = useState<string | null>(null);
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

	// Null until they are known, and "lost" when they can't be read: somebody whose
	// only way in is a provider has to hear that, not find no button.
	const [providers, setProviders] = useState<SSOProvider[] | "lost" | null>(null);

	const loadProviders = useCallback(() => {
		setProviders(null);
		getSsoProviders()
			.then(setProviders)
			.catch(() => setProviders("lost"));
	}, []);
	useEffect(loadProviders, [loadProviders]);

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

	// Where to next is the page's to say, which sees the session begin: it knows
	// what the visitor came for, an invitation say, and a second navigation from
	// here would take them away from it.
	const signIn = (token: string) => {
		forgetSignUp();
		forgetSecondStep();
		setSessionToken(token);
		getCurrentUser()
			.then((u) => setUser({ email: u.email, displayName: u.display_name }))
			.catch(() => {});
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

		try {
			const started = waiting ? await signUpOptions(waiting.ticket) : registrationOptions;
			if (!started) return;
			const credential = await startRegistration({ optionsJSON: started.options });

			sent = true;
			const result = await verifyRegistration(credential, deviceName());

			if (result.verified) {
				// First, and waited for: signing in leaves the page.
				await rememberSignUp(credential.id, result.token);
				signIn(result.token);
			} else {
				setError("Registration failed. Please try again.");
			}
		} catch (err) {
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
				signIn(result.token);
			} else {
				setError("Authentication failed. Please try again.");
			}
		} catch (err) {
			// Same NotAllowedError-as-cancellation rule as register —
			// kept inline rather than extracted because the friendly
			// copy differs: somebody new may have pressed this first.
			if (err instanceof Error && err.name === "NotAllowedError") {
				setError(NO_PASSKEY_USED);
			} else {
				setError(describeError(err, "Authentication failed. Please try again."));
			}
		} finally {
			setIsProcessing(false);
		}
	};

	const signingUp = hasPasskeys && mode !== "login";
	const offered = Array.isArray(providers) ? providers : [];

	return (
		<div>
			<h1
				// Another for each step, so that a screen reader says where they are.
				key={mode}
				ref={mode === opened.mode ? undefined : takeFocus}
				tabIndex={-1}
				className="outline-hidden text-center font-heading text-2xl font-extrabold text-foreground tracking-[-0.01em] text-balance"
			>
				{HEADLINE[signingUp ? mode : "login"]}
			</h1>

			<div className="mt-7 space-y-6">
				{error && (
					<div
						role="alert"
						className="px-4 py-3 rounded-[1.125rem] bg-destructive/10 text-destructive-ink text-sm font-medium"
					>
						{error}
					</div>
				)}

				{!hasPasskeys && (
					<p className="text-sm text-muted-foreground text-center">{NO_PASSKEYS_HERE}</p>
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

				{/* The providers stand beside the passkey, never in place of it, and
				    there are none where the deployment has set none up. */}
				{(mode === "login" || mode === "register-email") && offered.length > 0 && (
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
									className="w-full"
									size="lg"
									onClick={() => void handleSsoClick(provider)}
									disabled={isProcessing}
								>
									Continue with {provider.name}
								</Button>
							))}
						</div>
					</>
				)}
				{providers === "lost" && (
					<p className="text-sm text-muted-foreground text-center">
						Any other ways to sign in couldn't be loaded.{" "}
						<button type="button" className={LINKISH_QUIET} onClick={loadProviders}>
							Try again
						</button>
					</p>
				)}

				{hasPasskeys && (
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
