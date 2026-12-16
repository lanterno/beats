/**
 * Where every single sign-on provider sends the browser back
 * (`OIDC_REDIRECT_URI`). Hands the code to the API and moves on: a sign-in
 * to the app, a link to Settings, and a person who confirmed it's them to the page
 * they were on. On failure it says why and offers the way
 * back to that page, rather than dropping someone on a blank page with a code in the URL.
 */

import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";
import {
	completeSso,
	forgetSignUp,
	getCurrentUser,
	rememberOwn,
	saidOf,
	setSessionToken,
	setUser,
	takeSsoState,
	useAuth,
} from "@/features/auth";
import { describeError } from "@/shared/api";
import { takeReturnTo } from "@/shared/lib";
import { sessionAccountId } from "@/shared/session";
import { Button } from "@/shared/ui";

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

export default function SsoCallback() {
	const navigate = useNavigate();
	const { isAuthenticated } = useAuth();
	const [failure, setFailure] = useState<{ why: string; back: string | null } | null>(null);
	// One attempt: the API spends the state on the first, and a second
	// (StrictMode's double effect, a re-render) would only report it spent.
	const handled = useRef(false);

	useEffect(() => {
		if (handled.current) return;
		handled.current = true;

		// The page is kept for a sign-in that failed, which is tried again from home.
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
					toast.success(
						result.done ? saidOf(result.done) : "Thanks, it's you. Carry on where you were.",
					);
					navigate(takeReturnTo() ?? "/app", { replace: true });
					return;
				}
				if (!result.token) throw new Error("The sign-in returned no session.");
				forgetSignUp();
				setSessionToken(result.token);
				if (result.created) await rememberLink(result.provider);
				getCurrentUser()
					.then((u) => setUser({ email: u.email, displayName: u.display_name }))
					.catch(() => {});
				navigate(takeReturnTo() ?? "/app", { replace: true });
			})
			.catch((err) => fail(describeError(err, "Sign-in failed. Start again.")));
	}, [navigate]);

	return (
		<div className="min-h-screen bg-background flex items-center justify-center">
			<div className="text-center px-6 max-w-sm" aria-live="polite">
				{failure ? (
					<>
						<p className="text-base font-medium text-foreground">{failure.why}</p>
						<Button asChild className="mt-8">
							{failure.back ? (
								<Link to={failure.back} replace>
									Back to where you were
								</Link>
							) : (
								<Link to={isAuthenticated ? "/settings" : "/"} replace>
									{isAuthenticated ? "Back to Settings" : "Back to sign in"}
								</Link>
							)}
						</Button>
					</>
				) : (
					<p className="text-muted-foreground">Signing you in…</p>
				)}
			</div>
		</div>
	);
}
