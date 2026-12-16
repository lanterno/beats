import { type CodeWaiting, keptInThisTab } from "./codeWaiting";

/** The sign-up this tab waits for a code to go on with. */
export interface SignUpWaiting extends CodeWaiting {
	displayName: string;
	/** The code was right, so what is left is the passkey. */
	confirmed: boolean;
}

const kept = keptInThisTab<SignUpWaiting>("beats.sign-up");

export const keepSignUp = kept.keep;
export const signUpWaiting = kept.read;
/** When it is done with, and when anybody signs in some other way. */
export const forgetSignUp = kept.forget;
