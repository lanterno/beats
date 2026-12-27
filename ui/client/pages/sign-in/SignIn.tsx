/**
 * Signing in and signing up, for whoever is new and whoever returns: people often
 * don't know which they are. Everything that needs a session sends a signed-out
 * visitor here, with the page they came for kept (`shared/lib/returnTo.ts`).
 *
 * A code sent to an address is typed in here, and so is the code of an authenticator
 * app that a sign-in by email ends in.
 *
 * Somebody no account knows, whom a provider vouched for or a code showed to read an
 * address's mail, is asked here what they want,
 * and is asked again before it is linked to the account they then signed in to. An
 * account made that way is offered a way in of its own. This
 * page alone says where to next, once, and not before the last of that is answered.
 *
 * `/sign-in?new` opens on making an account, and so does an invitation to an
 * organisation, which says so.
 */

import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";
import {
	begin,
	ClaimSignIn,
	type CodeWaiting,
	type EmailSignedIn,
	EmailSignIn,
	emailSignInWaiting,
	FirstByEmail,
	FirstSignIn,
	type FirstSignInWaiting,
	firstByEmail,
	firstSignInWaiting,
	forgetEmailSignIn,
	forgetFirstSignIn,
	forgetNewAccount,
	forgetSecondStep,
	keepEmailSignIn,
	keepFirstSignIn,
	keepNewAccount,
	keepSecondStep,
	NewAccountOffer,
	newAccountThrough,
	rememberSignUp,
	SecondStep,
	type SecondStepWaiting,
	SignInForm,
	secondStepWaiting,
	signUpWaiting,
	takeUpSession,
	useAuth,
} from "@/features/auth";
import { APP_NAME, config } from "@/shared/config";
import { cameWithInvitation, takeReturnTo } from "@/shared/lib";
import { BrandMark, Panel, SkyBackdrop } from "@/shared/ui";

/** A small link straight on the sky, which glows to clear it (`.on-sky`). Focus rings it in
 * ink and underlines it, since the sunlight ring vanishes on the pale sky. */
const ON_SKY_LINK =
	"rounded-full text-foreground/80 hover:text-foreground underline-offset-[3px] hover:underline focus-visible:text-foreground focus-visible:underline focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-foreground";

export default function SignIn() {
	const { isAuthenticated, isLoading } = useAuth();
	const navigate = useNavigate();
	const [params] = useSearchParams();
	const left = useRef(false);
	const [asked, setAsked] = useState(firstSignInWaiting);
	const [code, setCode] = useState(emailSignInWaiting);
	const [step, setStep] = useState(secondStepWaiting);
	/** Whether the form was not what was here last: coming to it is then a change of view,
	 * and what the address of the page asks for was answered. */
	const [movedOn, setMovedOn] = useState(asked !== null || code !== null || step !== null);
	/** Why they are back at the form, where that was not their doing. */
	const [why, setWhy] = useState<string | null>(null);

	const ask = (next: FirstSignInWaiting | null) => {
		setWhy(null);
		setAsked(next);
		if (next) setMovedOn(true);
		if (next) keepFirstSignIn(next);
		else forgetFirstSignIn();
	};

	const wait = (next: CodeWaiting | null) => {
		setWhy(null);
		setCode(next);
		if (next) setMovedOn(true);
		if (next) keepEmailSignIn(next);
		else forgetEmailSignIn();
	};
	const stepTo = (next: SecondStepWaiting | null) => {
		setStep(next);
		if (next) keepSecondStep(next);
		else forgetSecondStep();
	};

	const [invited] = useState(cameWithInvitation);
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
		if (asked) keepNewAccount(token, asked.provider === null ? null : asked.provider_name);
		ask(null);
		begin(token);
	};

	const rightCode = (sent: CodeWaiting, { token, second_factor, first_time }: EmailSignedIn) => {
		if (token) {
			begin(token);
			return;
		}
		wait(null);
		if (second_factor) {
			stepTo({ ...second_factor, askedAt: Date.now() });
		} else if (asked?.claiming) {
			setWhy(`No account signs in with ${sent.email} yet. Sign in the way you usually do.`);
		} else if (first_time && takeUpSession()) {
			// Signed in here since, in another tab: they would take that account for the one
			// the address opened.
			toast.info(
				`This browser is signed in already, and ${sent.email} is on no account. Add it in Settings, or sign out first to make an account with it.`,
				{ duration: 15_000 },
			);
		} else if (first_time) {
			ask(firstByEmail(sent, first_time));
		}
	};

	const view = () => {
		if (isLoading || leaving)
			return <p className="text-center text-muted-foreground">Loading...</p>;
		if (madeThrough) {
			return (
				<NewAccountOffer
					provider={madeThrough.provider}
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
						if (linked) {
							toast.success(
								asked.provider === null
									? `${asked.email} signs you in now`
									: `${asked.provider_name} account linked`,
							);
						}
						ask(null);
					}}
				/>
			);
		}
		if (asked && !asked.claiming) {
			const Question = asked.provider === null ? FirstByEmail : FirstSignIn;
			return (
				<Question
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
		if (step) {
			return (
				<SecondStep
					waiting={step}
					onSession={begin}
					// The screen stays, to say why.
					onOver={forgetSecondStep}
					onLeave={() => stepTo(null)}
				/>
			);
		}
		if (code) {
			return (
				<EmailSignIn
					waiting={code}
					onChange={wait}
					onRight={(answer) => rightCode(code, answer)}
					onLeave={(why) => {
						wait(null);
						setWhy(why ?? null);
					}}
				/>
			);
		}
		if (asked) {
			return (
				<SignInForm
					key="claiming"
					takesPlace
					why={why}
					claiming={asked}
					onCode={wait}
					onBack={() => ask({ ...asked, claiming: false })}
				/>
			);
		}
		const signingUp = ((params.has("new") || invited) && !movedOn) || signUpWaiting() !== null;
		return (
			<>
				{invited && (
					<p className="mb-5 rounded-2xl bg-secondary px-4 py-3 text-[13px] leading-normal font-medium text-foreground">
						You have an invitation to an organisation. It opens once you are in: make an account, or
						sign in to the one you have. If it was sent to your address, use that one.
					</p>
				)}
				<SignInForm
					why={why}
					initialMode={signingUp ? "register-email" : "login"}
					onCode={wait}
					takesPlace={movedOn}
				/>
			</>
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
				<nav aria-label="More" className="on-sky flex gap-6 text-[12.5px] font-bold">
					{/* A copy somebody runs themselves has no home page (HomeOrDashboard). */}
					{config.apiBaseUrl !== "" && (
						<Link to="/" className={ON_SKY_LINK}>
							About {APP_NAME}
						</Link>
					)}
					<a href="/privacy.html" className={ON_SKY_LINK}>
						Privacy
					</a>
					{config.imprintUrl && (
						<a href={config.imprintUrl} className={ON_SKY_LINK}>
							Imprint
						</a>
					)}
				</nav>
			</main>
		</>
	);
}
