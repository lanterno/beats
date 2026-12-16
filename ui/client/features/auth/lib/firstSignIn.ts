import type { FirstSignIn, FirstTimeByEmail } from "../api/authApi";
import { type CodeWaiting, keptInThisTab } from "./codeWaiting";

/** Somebody no account knows, until they said what they want. */
export interface FirstSignInWaiting extends FirstSignIn {
	/** The id of the provider that vouched for them. Null for an address shown to be theirs
	 * with a code, which is then `email`. */
	provider: string | null;
	/** They have an account, so they sign in to it, and then are asked whether to link this. */
	claiming: boolean;
	/** The code sent to the address a new account is to have. */
	code?: CodeWaiting;
	/** An account was made with the address, and never confirmed it. */
	unconfirmed?: boolean;
	askedAt: number;
}

const kept = keptInThisTab<FirstSignInWaiting>("beats.first-sign-in");

export const keepFirstSignIn = kept.keep;
export const firstSignInWaiting = kept.read;
export const forgetFirstSignIn = kept.forget;

/** Who it is at the provider, the address first: anybody can call themselves anything. */
export const whoCame = ({ email, name }: Pick<FirstSignIn, "email" | "name">) => email ?? name;

/** The question for an address whose code was right, and which is on no account. */
export const firstByEmail = (
	{ ticket, email }: CodeWaiting,
	{ closed, unconfirmed }: FirstTimeByEmail,
): FirstSignInWaiting => ({
	ticket,
	email,
	closed,
	unconfirmed,
	provider: null,
	provider_name: "Email",
	name: null,
	email_verified: true,
	managed: false,
	address: "kept",
	claiming: false,
	askedAt: Date.now(),
});
