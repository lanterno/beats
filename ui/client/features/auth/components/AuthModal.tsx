import {
	browserSupportsWebAuthn,
	startAuthentication,
	startRegistration,
} from "@simplewebauthn/browser";
import { KeyRound, X } from "lucide-react";
import { type SyntheticEvent, useCallback, useEffect, useState } from "react";
import { ApiError, describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { BrandMark, Button } from "@/shared/ui";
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

type AuthMode = "register-email" | "register-code" | "register-passkey" | "login";

const HEADLINE: Record<AuthMode, string> = {
	"register-email": "Create your account",
	"register-code": "Confirm your email",
	"register-passkey": "Set up your passkey",
	login: "Sign in with your passkey",
};

const NO_PASSKEYS_HERE =
	"This browser can't use passkeys. To sign in with one, use a current Chrome, Firefox, Safari or Edge.";

/** The address is somebody's account already, so what is left is to sign in to it. */
const TO_SIGN_IN = ["ADDRESS_ON_ACCOUNT", "SIGN_UP_DONE"];

/** The API said no, as against an answer that never came or a fault of its own. */
const wasRefused = (err: unknown) => err instanceof ApiError && err.statusCode < 500;

const hasCode = (err: unknown, codes: string[]) =>
	err instanceof ApiError && err.code !== undefined && codes.includes(err.code);

interface AuthModalProps {
	open: boolean;
	onClose: () => void;
	initialMode?: "login" | "register-email";
}

export default function AuthModal({ open, onClose, initialMode = "login" }: AuthModalProps) {
	const [mode, setMode] = useState<AuthMode>(initialMode);
	const [error, setError] = useState<string | null>(null);
	const [isProcessing, setIsProcessing] = useState(false);
	const [webAuthnSupported, setWebAuthnSupported] = useState(true);

	const [email, setEmail] = useState("");
	const [displayName, setDisplayName] = useState("");
	const [registrationOptions, setRegistrationOptions] = useState<RegisterStartResponse | null>(
		null,
	);
	// A sign-up whose address is confirmed by a code, and then its options are asked
	// for as the passkey is made; none where no mail is sent.
	const [waiting, setWaiting] = useState<SignUpWaiting | null>(null);

	const [providers, setProviders] = useState<SSOProvider[]>([]);

	// Single sign-on — the second door. Leaves for the provider; the way back
	// is `/auth/callback` (SsoCallbackPage), not this dialog.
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

	useEffect(() => {
		if (!browserSupportsWebAuthn()) {
			setWebAuthnSupported(false);
		}
	}, []);

	// The providers this instance offers: none, on most, and then no buttons.
	useEffect(() => {
		if (!open) return;
		let cancelled = false;
		getSsoProviders().then((list) => {
			if (!cancelled) setProviders(list);
		});
		return () => {
			cancelled = true;
		};
	}, [open]);

	/** Open at `at`; a sign-up goes on where this tab left one. */
	const openAt = useCallback((at: "login" | "register-email") => {
		const kept = at === "register-email" ? signUpWaiting() : null;
		setWaiting(kept);
		setMode(kept ? (kept.confirmed ? "register-passkey" : "register-code") : at);
		setError(null);
		setEmail(kept?.email ?? "");
		setDisplayName(kept?.displayName ?? "");
		setRegistrationOptions(null);
	}, []);

	useEffect(() => {
		if (open) openAt(initialMode);
	}, [open, initialMode, openAt]);

	useEffect(() => {
		if (!open) return;
		const handleKey = (e: KeyboardEvent) => {
			if (e.key === "Escape" && !isProcessing) onClose();
		};
		document.addEventListener("keydown", handleKey);
		return () => document.removeEventListener("keydown", handleKey);
	}, [open, isProcessing, onClose]);

	if (!open) return null;

	// Where to next is the landing route's to say (`HomeOrDashboard`), which sees
	// the session begin: it knows what the visitor came for, an invitation say,
	// and a second navigation from here would take them away from it.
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
			// copy differs ("Authentication" vs "Registration").
			if (err instanceof Error && err.name === "NotAllowedError") {
				setError("Authentication was cancelled or timed out.");
			} else {
				setError(describeError(err, "Authentication failed. Please try again."));
			}
		} finally {
			setIsProcessing(false);
		}
	};

	return (
		<div className="fixed inset-0 z-50 flex items-center justify-center">
			<button
				type="button"
				aria-label="Close"
				// "Close dialog" is the one to find.
				aria-hidden="true"
				tabIndex={-1}
				disabled={isProcessing}
				className="absolute inset-0 w-full bg-veil backdrop-blur-sm"
				// A stray click, on the way back from the mail say, leaves the code's box open.
				onClick={mode === "register-code" ? undefined : onClose}
			/>
			<div className="relative w-full max-w-md mx-6 rounded-[1.75rem] bg-card p-8 shadow-card animate-in fade-in zoom-in-95 duration-200">
				{/* Close button */}
				<button
					type="button"
					aria-label="Close dialog"
					onClick={onClose}
					disabled={isProcessing}
					className="absolute top-4 right-4 grid place-items-center w-8 h-8 rounded-full text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
				>
					<X size={18} />
				</button>

				{!webAuthnSupported && providers.length === 0 ? (
					<div className="text-center">
						<h2 className="text-2xl font-heading font-extrabold text-foreground mb-4">
							Browser Not Supported
						</h2>
						<p className="text-muted-foreground">{NO_PASSKEYS_HERE}</p>
					</div>
				) : (
					<>
						{/* Header */}
						<div className="text-center mb-8">
							<BrandMark className="w-14 h-14 mx-auto mb-4" />
							<h2 className="font-heading text-3xl font-extrabold text-foreground tracking-[-0.01em]">
								{APP_NAME}
							</h2>
							<p className="mt-2 font-medium text-muted-foreground">
								{webAuthnSupported ? HEADLINE[mode] : "Sign in"}
							</p>
						</div>

						{/* Error message */}
						{error && (
							<div
								role="alert"
								className="mb-6 px-4 py-3 rounded-[1.125rem] bg-destructive/10 text-destructive-ink text-sm font-medium"
							>
								{error}
							</div>
						)}

						{!webAuthnSupported && (
							<p className="text-sm text-muted-foreground text-center">{NO_PASSKEYS_HERE}</p>
						)}

						{/* Register: email step */}
						{webAuthnSupported && mode === "register-email" && (
							<form onSubmit={handleEmailSubmit} className="space-y-4">
								<div>
									<label
										htmlFor="auth-email"
										className="block font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground mb-[5px]"
									>
										Email
									</label>
									<input
										id="auth-email"
										type="email"
										required
										value={email}
										onChange={(e) => setEmail(e.target.value)}
										placeholder="you@example.com"
										className="w-full rounded-xl bg-secondary py-2.5 px-3 text-foreground placeholder:text-muted-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent"
										autoFocus
									/>
								</div>
								<div>
									<label
										htmlFor="auth-displayName"
										className="block font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground mb-[5px]"
									>
										Display name{" "}
										<span className="normal-case tracking-normal font-medium">(optional)</span>
									</label>
									<input
										id="auth-displayName"
										type="text"
										value={displayName}
										onChange={(e) => setDisplayName(e.target.value)}
										placeholder="Your name"
										maxLength={100}
										className="w-full rounded-xl bg-secondary py-2.5 px-3 text-foreground placeholder:text-muted-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent"
									/>
								</div>
								<Button
									type="submit"
									className="w-full"
									size="lg"
									disabled={isProcessing || !email}
								>
									{isProcessing ? "One moment..." : "Continue"}
								</Button>
							</form>
						)}

						{/* Register: the code sent to the address */}
						{webAuthnSupported && mode === "register-code" && waiting && (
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

						{/* Register: passkey step */}
						{mode === "register-passkey" && (
							<div className="space-y-4">
								<p className="text-sm text-muted-foreground text-center">
									One more step for <span className="text-foreground font-medium">{email}</span>: a
									passkey to sign in with.
								</p>
								<Button
									className="w-full"
									size="lg"
									onClick={handleRegisterPasskey}
									disabled={isProcessing}
								>
									{isProcessing ? "Setting up..." : "Set Up Passkey"}
								</Button>
								<p className="text-xs text-muted-foreground text-center">
									You'll use your device's biometrics (Face ID, Touch ID, Windows Hello, etc.) to
									sign in securely.
								</p>
							</div>
						)}

						{/* Login */}
						{webAuthnSupported && mode === "login" && (
							<div className="space-y-4">
								<Button className="w-full" size="lg" onClick={handleLogin} disabled={isProcessing}>
									{isProcessing ? "Authenticating..." : "Sign In with Passkey"}
								</Button>
								<p className="text-xs text-muted-foreground text-center">
									Use your registered passkey to sign in.
								</p>
							</div>
						)}

						{/* Single sign-on — offered alongside, never instead of, the
						    passkey login above. Absent when no provider is set up. */}
						{providers.length > 0 && (mode === "login" || mode === "register-email") && (
							<div className="mt-6">
								{webAuthnSupported && (
									<div className="flex items-center gap-3 mb-4">
										<span className="h-px flex-1 bg-border" />
										<span className="text-[10.5px] font-bold text-muted-foreground uppercase tracking-[0.14em]">
											or
										</span>
										<span className="h-px flex-1 bg-border" />
									</div>
								)}
								<div className="space-y-2">
									{providers.map((provider) => (
										<Button
											key={provider.id}
											type="button"
											variant="outline"
											className="w-full"
											size="lg"
											onClick={() => void handleSsoClick(provider)}
											disabled={isProcessing}
										>
											<KeyRound size={16} />
											Continue with {provider.name}
										</Button>
									))}
								</div>
							</div>
						)}

						{/* Mode switch: both are ways to a passkey. */}
						{webAuthnSupported && (
							<div className="mt-8 pt-6 border-t border-border">
								{mode === "login" && (
									<button
										type="button"
										className="text-[12.5px] font-bold text-muted-foreground hover:text-foreground transition-colors w-full text-center rounded-full focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
										onClick={() => openAt("register-email")}
										disabled={isProcessing}
									>
										Create an account
									</button>
								)}
								{mode !== "login" && (
									<button
										type="button"
										className="text-[12.5px] font-bold text-muted-foreground hover:text-foreground transition-colors w-full text-center rounded-full focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
										onClick={() => leaveSignUp("login")}
										disabled={isProcessing}
									>
										Already have a passkey? Sign in
									</button>
								)}
							</div>
						)}
					</>
				)}
			</div>
		</div>
	);
}
