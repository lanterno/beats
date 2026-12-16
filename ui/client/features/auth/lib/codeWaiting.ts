/**
 * What this tab waits for a code to go on with. Reading the mail may reload the
 * page, on a phone above all, and a code works only with the ticket it was asked
 * for with.
 */
export interface CodeWaiting {
	ticket: string;
	email: string;
	/** When the last code was asked for, and when another may be, in ms. */
	askedAt: number;
	resendAt: number;
}

/** What is kept of a code just sent to `email`. */
export function waitingFor(
	email: string,
	sent: { ticket: string; resend_in_seconds: number },
): CodeWaiting {
	const askedAt = Date.now();
	return {
		ticket: sent.ticket,
		email,
		askedAt,
		resendAt: askedAt + sent.resend_in_seconds * 1000,
	};
}

export const ANOTHER_MAY_COME =
	"The answer got lost. If another code comes, it won't work here: send one more.";

/** Longer than the API keeps any of them: past it there is nothing to go on with. */
const FORGOTTEN_AFTER = 30 * 60_000;

export function keptInThisTab<T extends { askedAt: number }>(key: string) {
	return {
		keep(waiting: T): void {
			try {
				sessionStorage.setItem(key, JSON.stringify(waiting));
			} catch {
				// Storage is full or off: it goes on, and a reload starts it over.
			}
		},
		read(): T | null {
			try {
				const kept = JSON.parse(sessionStorage.getItem(key) ?? "null") as T | null;
				return kept && Date.now() - kept.askedAt < FORGOTTEN_AFTER ? kept : null;
			} catch {
				return null;
			}
		},
		forget(): void {
			try {
				sessionStorage.removeItem(key);
			} catch {
				// Nothing was kept, then.
			}
		},
	};
}
