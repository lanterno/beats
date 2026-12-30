/**
 * Where each single sign-on provider sends the browser back: to an address of its own
 * (`/auth/callback/google`), or to the one they share where the deployment names no
 * other. Hands the code to the API and moves on: a sign-in to the app, by way of its
 * second step where the account has one, somebody no account knows to the question on
 * `/sign-in`, a link to Settings, and a person who confirmed
 * it's them to the page they were on. On failure it says why and offers the way back to
 * that page, rather than dropping someone on a blank page with a code in the URL.
 */

import { type ReactNode, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { toast } from "sonner";
import {
	begin,
	completeSso,
	firstSignInWaiting,
	forgetFirstSignIn,
	forgetSecondStep,
	keepFirstSignIn,
	keepSecondStep,
	rememberActed,
	rememberOwnLink,
	SecondStep,
	type SecondStepWaiting,
	saidOf,
	secondStepWaiting,
	setSessionToken,
	takeSsoState,
	useAuth,
	whereNext,
} from "@/features/auth";
import { describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { takeReturnTo } from "@/shared/lib";
import { sessionAccountId } from "@/shared/session";
import { Button, Panel, SkyBackdrop } from "@/shared/ui";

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
	const { provider = null } = useParams();
	const { isAuthenticated } = useAuth();
	const [failure, setFailure] = useState<{ why: string; back: string | null } | null>(null);
	const [step, setStep] = useState(stepLeft);
	// One attempt: the API spends the state on the first, and a second
	// (StrictMode's double effect, a re-render) would only report it spent.
	const handled = useRef(false);

	/** Signed in, and on to the page they came for. */
	const enter = (token: string) => {
		begin(token);
		navigate(whereNext(), { replace: true });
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
			// Never its `error_description`: that is for whoever registered the app, and
			// anybody can link to this page with one of their own.
			fail(
				providerError === "access_denied"
					? "Sign-in was cancelled."
					: "The provider couldn't sign you in. Start again, or use another way in.",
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

		completeSso(code, state, { provider, iss: params.get("iss") })
			.then(async (result) => {
				if (result.intent === "link") {
					await rememberOwnLink(result.provider);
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
				if (result.first_time) {
					if (sessionAccountId()) {
						// Signed in here since, in another tab: they would take that account
						// for the one their sign-in opened.
						const name = result.first_time.provider_name;
						fail(
							`No ${APP_NAME} account is linked to this ${name} account, and this browser is signed in to another one. Link it in Settings, or sign out first to make an account.`,
						);
						return;
					}
					keepFirstSignIn({
						...result.first_time,
						provider: result.provider,
						claiming: false,
						askedAt: Date.now(),
					});
					navigate("/sign-in", { replace: true });
					return;
				}
				// They came to link another account at this provider, and found the one that
				// is linked: an account has one at each.
				if (firstSignInWaiting()?.provider === result.provider) forgetFirstSignIn();
				if (result.second_factor) {
					const waiting = { ...result.second_factor, askedAt: Date.now() };
					keepSecondStep(waiting);
					setStep(waiting);
					return;
				}
				if (!result.token) throw new Error("The sign-in returned no session.");
				enter(result.token);
			})
			.catch((err) => fail(describeError(err, "Sign-in failed. Start again.")));
	}, []);

	if (step) {
		return (
			<Shell>
				<Panel className="w-full max-w-md" padding="p-6 sm:p-8">
					<SecondStep
						waiting={step}
						onSession={enter}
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
			<h1 className="sr-only">Signing in</h1>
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
