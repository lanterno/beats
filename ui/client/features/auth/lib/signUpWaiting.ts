/**
 * The sign-up this tab waits for a code to go on with. Reading the mail may
 * reload the page, on a phone above all, and the code works only with the
 * ticket it was asked for with.
 */
export interface SignUpWaiting {
	ticket: string;
	email: string;
	displayName: string;
	/** When the last code was asked for, and when another may be, in ms. */
	askedAt: number;
	resendAt: number;
	/** The code was right, so what is left is the passkey. */
	confirmed: boolean;
}

const KEY = "beats.sign-up";

/** Longer than the API keeps any of them: past it there is nothing to go on with. */
const FORGOTTEN_AFTER = 30 * 60_000;

export function keepSignUp(waiting: SignUpWaiting): void {
	try {
		sessionStorage.setItem(KEY, JSON.stringify(waiting));
	} catch {
		// Storage is full or off: the sign-up goes on, and a reload starts it over.
	}
}

export function signUpWaiting(): SignUpWaiting | null {
	try {
		const kept = JSON.parse(sessionStorage.getItem(KEY) ?? "null") as SignUpWaiting | null;
		return kept && Date.now() - kept.askedAt < FORGOTTEN_AFTER ? kept : null;
	} catch {
		return null;
	}
}

/** When it is done with, and when anybody signs in some other way. */
export function forgetSignUp(): void {
	try {
		sessionStorage.removeItem(KEY);
	} catch {
		// Nothing was kept, then.
	}
}
