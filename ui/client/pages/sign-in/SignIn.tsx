/**
 * Signing in and signing up, for whoever is new and whoever returns: people often
 * don't know which they are. Everything that needs a session sends a signed-out
 * visitor here, with the page they came for kept (`shared/lib/returnTo.ts`).
 *
 * `/sign-in?new` opens on making an account.
 */

import { useEffect, useRef } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { SignInForm, signUpWaiting, useAuth } from "@/features/auth";
import { APP_NAME } from "@/shared/config";
import { takeReturnTo } from "@/shared/lib";
import { BrandMark, Panel, SkyBackdrop } from "@/shared/ui";

export default function SignIn() {
	const { isAuthenticated, isLoading } = useAuth();
	const navigate = useNavigate();
	const [params] = useSearchParams();
	const left = useRef(false);

	// Once only: the page they came for is taken as it is read, and a second pass
	// would land on /app instead.
	useEffect(() => {
		if (isLoading || !isAuthenticated || left.current) return;
		left.current = true;
		navigate(takeReturnTo() ?? "/app", { replace: true });
	}, [isLoading, isAuthenticated, navigate]);

	const signingUp = params.has("new") || signUpWaiting() !== null;

	return (
		<>
			<SkyBackdrop />
			<main className="min-h-screen flex flex-col items-center justify-center gap-6 px-4 py-10">
				<Link
					to="/"
					aria-label={`${APP_NAME}, home`}
					className="rounded-[1rem] focus-visible:outline-hidden focus-visible:ring-[3px] focus-visible:ring-ring"
				>
					<BrandMark className="w-14 h-14" />
				</Link>
				<Panel className="w-full max-w-md" padding="p-6 sm:p-8">
					{isLoading || isAuthenticated ? (
						<p className="text-center text-muted-foreground">Loading...</p>
					) : (
						<SignInForm initialMode={signingUp ? "register-email" : "login"} />
					)}
				</Panel>
			</main>
		</>
	);
}
