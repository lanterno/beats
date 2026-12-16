/**
 * Where every single sign-on provider sends the browser back
 * (`OIDC_REDIRECT_URI`). Hands the code to the API and moves on: a sign-in
 * to the app, by way of its second step where the account has one, a link to Settings, and a person who confirmed it's them to the page
 * they were on. On failure it says why and offers the way
 * back to that page, rather than dropping someone on a blank page with a code in the URL.
 */

import { type ReactNode, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";
import {
	completeSso,
	forgetSecondStep,
	forgetSignUp,
	getCurrentUser,
	keepSecondStep,
	rememberActed,
	rememberOwn,
	SecondStep,
	type SecondStepWaiting,
	saidOf,
	secondStepWaiting,
	setSessionToken,
	setUser,
	takeSsoState,
	useAuth,
} from "@/features/auth";
import { describeError } from "@/shared/api";
import { takeReturnTo } from "@/shared/lib";
import { sessionAccountId } from "@/shared/session";
import { Button, Panel, SkyBackdrop } from "@/shared/ui";

/**
 * The person linked it here, or signed up with it, so it is no news to this
 * browser. The API answers which provider and not which row, so that is read; if
 * it can't be, they are told of it.
 */
async function rememberLink(provider: string): Promise<void> {
	try {
		const { identities } = await getCurrentUser();
		const linked = identities.find((i) => i.provider === provider);
		if (linked) rememberOwn("link", linked.linked_at);
	} catch {
		// Told, then.
	}
}

/** The step a reload of this page goes on with: there is no new answer to read then. */
function stepLeft(): SecondStepWaiting | null {
	const params = new URLSearchParams(window.location.search);
	if (params.has("code") || params.has("error") || sessionAccountId()) return null;
	return secondStepWaiting();
}

function Shell({ children }: { children: ReactNode }) {
	return (
		<>
			<SkyBackdrop />
			<main className="min-h-screen flex items-center justify-center px-4 py-10">{children}</main>
		</>
	);
}

export default function SsoCallback() {
	const navigate = useNavigate();
	const { isAuthenticated } = useAuth();
	const [failure, setFailure] = useState<{ why: string; back: string | null } | null>(null);
	const [step, setStep] = useState(stepLeft);
	// One attempt: the API spends the state on the first, and a second
	// (StrictMode's double effect, a re-render) would only report it spent.
	const handled = useRef(false);

	/** Signed in, and on to the page they came for. `linked` is the provider an account was just made with. */
	const enter = async (token: string, linked?: string) => {
		forgetSignUp();
		forgetSecondStep();
		setSessionToken(token);
		if (linked) await rememberLink(linked);
		getCurrentUser()
			.then((u) => setUser({ email: u.email, displayName: u.display_name }))
			.catch(() => {});
		navigate(takeReturnTo() ?? "/app", { replace: true });
	};

	// biome-ignore lint/correctness/useExhaustiveDependencies: once, for the address the page was opened at
	useEffect(() => {
		if (handled.current || step) return;
		handled.current = true;
		forgetSecondStep();

		// The page is kept for a sign-in that failed, which is tried again from there.
		const fail = (why: string) =>
			setFailure({ why, back: sessionAccountId() ? takeReturnTo() : null });

		const params = new URLSearchParams(window.location.search);
		// The code is single-use, but it has no business in the history either.
		window.history.replaceState({}, "", window.location.pathname);

		const providerError = params.get("error");
		if (providerError) {
			takeSsoState(params.get("state") ?? "");
			fail(
				providerError === "access_denied"
					? "Sign-in was cancelled."
					: params.get("error_description") || `The provider refused (${providerError}).`,
			);
			return;
		}

		const code = params.get("code");
		const state = params.get("state");
		// Only a callback this tab started is finished. Anything else is a
		// link someone else made — finishing it would sign this browser into
		// their account.
		if (!code || !state || !takeSsoState(state)) {
			fail("This sign-in wasn't started here, or has already finished. Start again.");
			return;
		}

		completeSso(code, state)
			.then(async (result) => {
				if (result.intent === "link") {
					await rememberLink(result.provider);
					toast.success("Identity linked");
					navigate(takeReturnTo() ?? "/settings", { replace: true });
					return;
				}
				if (result.intent === "confirm") {
					if (result.token) setSessionToken(result.token);
					if (result.done) rememberActed(result.done);
					toast.success(
						result.done ? saidOf(result.done) : "Thanks, it's you. Carry on where you were.",
					);
					navigate(takeReturnTo() ?? "/app", { replace: true });
					return;
				}
				if (result.second_factor) {
					const waiting = { ...result.second_factor, askedAt: Date.now() };
					keepSecondStep(waiting);
					setStep(waiting);
					return;
				}
				if (!result.token) throw new Error("The sign-in returned no session.");
				await enter(result.token, result.created ? result.provider : undefined);
			})
			.catch((err) => fail(describeError(err, "Sign-in failed. Start again.")));
	}, []);

	if (step) {
		return (
			<Shell>
				<Panel className="w-full max-w-md" padding="p-6 sm:p-8">
					<SecondStep
						waiting={step}
						onSession={(token) => void enter(token)}
						onOver={forgetSecondStep}
						// What they came for is kept, for the sign-in that follows.
						onLeave={() => {
							forgetSecondStep();
							navigate("/sign-in", { replace: true });
						}}
					/>
				</Panel>
			</Shell>
		);
	}

	return (
		<Shell>
			<Panel className="w-full max-w-md text-center" padding="p-6 sm:p-8" aria-live="polite">
				{failure ? (
					<>
						<p className="text-base font-medium text-foreground">{failure.why}</p>
						<Button asChild className="mt-8">
							{failure.back ? (
								<Link to={failure.back} replace>
									Back to where you were
								</Link>
							) : (
								<Link to={isAuthenticated ? "/settings" : "/sign-in"} replace>
									{isAuthenticated ? "Back to Settings" : "Back to sign in"}
								</Link>
							)}
						</Button>
					</>
				) : (
					<p className="text-muted-foreground">Signing you in…</p>
				)}
			</Panel>
		</Shell>
	);
}
