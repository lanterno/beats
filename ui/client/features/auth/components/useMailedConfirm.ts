import { useEffect, useState } from "react";
import { describeError } from "@/shared/api";
import {
	confirmWithMailedCode,
	sendConfirmCode,
	type WayInAct,
	type WayInActed,
} from "../api/authApi";
import { ANOTHER_MAY_COME, type CodeWaiting, waitingFor } from "../lib/codeWaiting";
import { confirmWaiting, forgetConfirm, keepConfirm } from "../lib/confirmWaiting";
import { hasCode, wasRefused } from "../lib/refused";

/** For how long the API takes a code (`CODE_LASTS` in `auth/email_codes.py`). After that
 * it is no code that waits, and asking for one sends one. */
const CODE_LASTS = 10 * 60_000;

/**
 * The person shown to be themselves with a code sent to an address that opens the
 * account, for `act` or to renew the sign-in, across a reload. One that waits is gone
 * on with by itself only where nothing is to be removed with it: they may have left
 * that one half done, and be asked about another thing now.
 */
export function useMailedConfirm({
	act,
	addresses,
	beforeLeaving,
	onDone,
	onFailed,
}: {
	act?: WayInAct;
	addresses: readonly string[];
	/** Reading the mail may be the end of the page, on a phone. */
	beforeLeaving?: () => void;
	onDone: (done: WayInActed | null) => void;
	/** The code was right, and what it was for was refused. */
	onFailed: (error: unknown) => void;
}) {
	const left = () => {
		const waiting = confirmWaiting();
		const good = waiting && Date.now() - waiting.askedAt < CODE_LASTS;
		return good && addresses.includes(waiting.email) ? waiting : null;
	};
	const [waiting, setWaiting] = useState<CodeWaiting | null>(() => (act ? null : left()));
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	// Opened on a code that waits: they may go back to the mail, and the page with it.
	// biome-ignore lint/correctness/useExhaustiveDependencies: once, as it opens
	useEffect(() => {
		if (waiting) beforeLeaving?.();
	}, []);

	const send = async (address: string) => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			const next = waitingFor(address, await sendConfirmCode(address));
			keepConfirm(next);
			setWaiting(next);
		} catch (err) {
			setError(
				waiting && !wasRefused(err)
					? ANOTHER_MAY_COME
					: describeError(err, "Couldn't send a code. Try again."),
			);
		} finally {
			setBusy(false);
		}
	};

	return {
		waiting,
		busy,
		error,
		/** By a code to this address: the one that waits, or a new one. */
		choose: (address: string) => {
			beforeLeaving?.();
			const kept = left();
			if (kept?.email === address) setWaiting(kept);
			else void send(address);
		},
		another: () => void (waiting && send(waiting.email)),
		confirm: async (code: string) => {
			if (busy || !waiting) return;
			setBusy(true);
			setError(null);
			try {
				const done = await confirmWithMailedCode(waiting.ticket, code, act);
				forgetConfirm();
				onDone(done);
			} catch (err) {
				if (hasCode(err, ["CODE_EXPIRED"])) forgetConfirm();
				else if (act && wasRefused(err) && !hasCode(err, ["CODE_WRONG", "RATE_LIMITED"])) {
					forgetConfirm();
					onFailed(err);
					return;
				}
				setError(
					wasRefused(err)
						? describeError(err, "Couldn't check the code. Try again.")
						: "The answer got lost. Try again, or send another code if this one no longer works.",
				);
				setBusy(false);
			}
		},
		leave: () => {
			forgetConfirm();
			setWaiting(null);
			setError(null);
		},
	};
}
