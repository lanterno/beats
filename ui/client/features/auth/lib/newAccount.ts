import { accountIdOf, sessionAccountId } from "@/shared/session";
import { keptInThisTab } from "./codeWaiting";

/** An account just made here through a provider, which is its only way in yet. */
interface NewAccount {
	/** Its id: whoever signs in to another in this tab is offered nothing. */
	account: string | null;
	/** What the provider is called. */
	provider: string;
	askedAt: number;
}

const kept = keptInThisTab<NewAccount>("beats.new-account");

/** Before it is signed in to, which is when the page looks. */
export const keepNewAccount = (token: string, provider: string) =>
	kept.keep({ account: accountIdOf(token), provider, askedAt: Date.now() });

/** The provider's name, where the account signed in to is that one. */
export function newAccountThrough(): string | null {
	const made = kept.read();
	return made?.account && made.account === sessionAccountId() ? made.provider : null;
}

export const forgetNewAccount = kept.forget;
