import { sessionAccountId } from "@/shared/session";
import { type CodeWaiting, keptInThisTab } from "./codeWaiting";

/** The code this tab waits for to show that it's the person (`useMailedConfirm`). */
interface ConfirmWaiting extends CodeWaiting {
	/** Whose it is: the tab may be signed in to another account by now. */
	account: string;
}

const kept = keptInThisTab<ConfirmWaiting>("beats.confirm");

export function keepConfirm(waiting: CodeWaiting): void {
	const account = sessionAccountId();
	if (account) kept.keep({ ...waiting, account });
}

export function confirmWaiting(): CodeWaiting | null {
	const waiting = kept.read();
	return waiting?.account === sessionAccountId() ? waiting : null;
}

export const forgetConfirm = kept.forget;
