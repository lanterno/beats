import type { FirstSignIn } from "../api/authApi";
import { type CodeWaiting, keptInThisTab } from "./codeWaiting";

/** Somebody a provider vouched for and no account knows, until they said what they want. */
export interface FirstSignInWaiting extends FirstSignIn {
	/** The provider's id. */
	provider: string;
	/** They have an account, so they sign in to it, and then are asked whether to link this. */
	claiming: boolean;
	/** The code sent to the address a new account is to have. */
	code?: CodeWaiting;
	askedAt: number;
}

const kept = keptInThisTab<FirstSignInWaiting>("beats.first-sign-in");

export const keepFirstSignIn = kept.keep;
export const firstSignInWaiting = kept.read;
export const forgetFirstSignIn = kept.forget;

/** Who it is at the provider, the address first: anybody can call themselves anything. */
export const whoCame = ({ email, name }: Pick<FirstSignIn, "email" | "name">) => email ?? name;
