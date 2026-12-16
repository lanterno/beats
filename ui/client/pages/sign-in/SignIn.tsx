/**
 * Signing in and signing up, for whoever is new and whoever returns: people often
 * don't know which they are. Everything that needs a session sends a signed-out
 * visitor here, with the page they came for kept (`shared/lib/returnTo.ts`).
 *
 * Somebody a provider vouched for and no account knows is asked here what they want,
 * and is asked again before it is linked to the account they then signed in to. An
 * account made that way is offered a way in of its own. This
 * page alone says where to next, once, and not before the last of that is answered.
 *
 * `/sign-in?new` opens on making an account.
 */

import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";
import {
	begin,
	ClaimSignIn,
	FirstSignIn,
	type FirstSignInWaiting,
	firstSignInWaiting,
	forgetFirstSignIn,
	forgetNewAccount,
	keepFirstSignIn,
	keepNewAccount,
	NewAccountOffer,
	newAccountThrough,
	rememberSignUp,
	SignInForm,
	signUpWaiting,
	useAuth,
} from "@/features/auth";
import { APP_NAME } from "@/shared/config";
import { takeReturnTo } from "@/shared/lib";
import { BrandMark, Panel, SkyBackdrop } from "@/shared/ui";

export default function SignIn() {
	const { isAuthenticated, isLoading } = useAuth();
	const navigate = useNavigate();
	const [params] = useSearchParams();
	const left = useRef(false);
	const [asked, setAsked] = useState(firstSignInWaiting);
	const [beganWithQuestion] = useState(asked !== null);
	/** Why the question went away, where nobody answered it. */
	const [why, setWhy] = useState<string | null>(null);

	const ask = (next: FirstSignInWaiting | null) => {
		setWhy(null);
		setAsked(next);
		if (next) keepFirstSignIn(next);
		else forgetFirstSignIn();
	};

	const [offerDone, setOfferDone] = useState(false);
	// Read as the page is drawn: the session begins before any state set with it.
	const madeThrough = isAuthenticated && !offerDone ? newAccountThrough() : null;
	const leaving = !isLoading && isAuthenticated && !asked?.claiming && !madeThrough;

	// Once only: the page they came for is taken as it is read, and a second pass
	// would land on /app instead.
	useEffect(() => {
		if (!leaving || left.current) return;
		left.current = true;
		forgetFirstSignIn();
		navigate(takeReturnTo() ?? "/app", { replace: true });
	}, [leaving, navigate]);

	const made = async (token: string) => {
		// First, and waited for: signing in leaves the page.
		await rememberSignUp(token);
		if (asked) keepNewAccount(token, asked.provider_name);
		ask(null);
		begin(token);
	};

	const view = () => {
		if (isLoading || leaving)
			return <p className="text-center text-muted-foreground">Loading...</p>;
		if (madeThrough) {
			return (
				<NewAccountOffer
					provider={madeThrough}
					onDone={() => {
						forgetNewAccount();
						setOfferDone(true);
					}}
				/>
			);
		}
		if (asked && isAuthenticated) {
			return (
				<ClaimSignIn
					asked={asked}
					onDone={(linked) => {
						if (linked) toast.success(`${asked.provider_name} account linked`);
						ask(null);
					}}
				/>
			);
		}
		if (asked?.claiming) {
			return (
				<SignInForm
					key="claiming"
					takesPlace
					claiming={asked}
					onBack={() => ask({ ...asked, claiming: false })}
				/>
			);
		}
		if (asked) {
			return (
				<FirstSignIn
					asked={asked}
					onChange={ask}
					onMade={made}
					onLeave={(why) => {
						ask(null);
						setWhy(why ?? null);
					}}
				/>
			);
		}
		const signingUp = params.has("new") || signUpWaiting() !== null;
		return (
			<SignInForm
				why={why}
				initialMode={signingUp ? "register-email" : "login"}
				takesPlace={beganWithQuestion}
			/>
		);
	};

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
					{view()}
				</Panel>
			</main>
		</>
	);
}
