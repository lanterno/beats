import { accountIdOf, sessionAccountId } from "@/shared/session";
import { keptInThisTab } from "./codeWaiting";

/** An account just made here through a provider or an address, its only way in yet. */
interface NewAccount {
	/** Its id: whoever signs in to another in this tab is offered nothing. */
	account: string | null;
	/** What the provider is called. Null for an address. */
	provider: string | null;
	askedAt: number;
}

const kept = keptInThisTab<NewAccount>("beats.new-account");

/** Before it is signed in to, which is when the page looks. */
export const keepNewAccount = (token: string, provider: string | null) =>
	kept.keep({ account: accountIdOf(token), provider, askedAt: Date.now() });

/** What it was made through, where the account signed in to is that one. */
export function newAccountThrough(): Pick<NewAccount, "provider"> | null {
	const made = kept.read();
	return made?.account && made.account === sessionAccountId() ? made : null;
}

export const forgetNewAccount = kept.forget;
