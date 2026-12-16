import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { describeError } from "@/shared/api";
import { sessionAccountId } from "@/shared/session";
import { getCurrentUser, letAddressSignIn, proveAddress, sendAddressCode } from "../api/authApi";
import { waysInChanged } from "../api/queries";
import { ANOTHER_MAY_COME, type CodeWaiting, keptInThisTab, waitingFor } from "../lib/codeWaiting";
import { hasCode, wasRefused } from "../lib/refused";
import { rememberOwn } from "../lib/told";

interface AddressWaiting extends CodeWaiting {
	/** Whose it is: the tab may be signed in to another account by now. */
	account: string;
	/** It is on the account, and the code is for it to open that from now on. */
	toSignIn: boolean;
}

const kept = keptInThisTab<AddressWaiting>("beats.address");
const waitingHere = () => {
	const waiting = kept.read();
	return waiting?.account === sessionAccountId() ? waiting : null;
};

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

/**
 * An address shown to be the person's with a code sent to it, across a reload: to be on
 * the account or, once it is, to open it.
 * `freshly` is `useFreshSignIn`'s, since asking for the code takes a recent sign-in.
 */
export function useProveAddress(
	freshly: <T>(call: () => Promise<T>) => Promise<T | null>,
	onProved: (address: string, toSignIn: boolean) => void,
) {
	const cache = useQueryClient();
	const [waiting, setWaiting] = useState(waitingHere);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	const stop = () => {
		kept.forget();
		setWaiting(null);
		setError(null);
	};

	/** Whether it is done, whatever this tab was answered. */
	const isDone = async ({ email, toSignIn }: AddressWaiting): Promise<boolean> => {
		const addresses = await getCurrentUser().then(
			(user) => user.addresses ?? [],
			() => [],
		);
		const there = addresses.find((a) => a.proved_at && same(a.address, email));
		const since = toSignIn ? there?.signs_in_since : there?.proved_at;
		if (!since) return false;
		rememberOwn("address", since);
		await waysInChanged(cache);
		return true;
	};

	/** Mail a code to it, or another one. True once it went. */
	const ask = async (address: string, toSignIn = false): Promise<boolean> => {
		const account = sessionAccountId();
		if (busy || !account) return false;
		setBusy(true);
		setError(null);
		try {
			const sent = await freshly(() => sendAddressCode(address, toSignIn));
			if (!sent) return false;
			const next = { ...waitingFor(address, sent), account, toSignIn };
			kept.keep(next);
			setWaiting(next);
			return true;
		} catch (err) {
			setError(
				waiting && !wasRefused(err)
					? ANOTHER_MAY_COME
					: describeError(err, "Couldn't send a code. Try again."),
			);
			return false;
		} finally {
			setBusy(false);
		}
	};

	const confirm = async (code: string): Promise<void> => {
		if (busy || !waiting) return;
		setBusy(true);
		setError(null);
		try {
			const since = waiting.toSignIn
				? (await letAddressSignIn(waiting.ticket, code)).signs_in_since
				: (await proveAddress(waiting.ticket, code)).proved_at;
			// Before the account is read again, which the notice of a new one reads too.
			rememberOwn("address", since);
			stop();
			// Before that read too, which would show an empty form meanwhile.
			onProved(waiting.email, waiting.toSignIn);
			await waysInChanged(cache);
		} catch (err) {
			// The code is spent by a right answer, and the answer may have been lost.
			const spent = !wasRefused(err) || hasCode(err, ["CODE_EXPIRED"]);
			if (spent && (await isDone(waiting))) {
				stop();
				onProved(waiting.email, waiting.toSignIn);
				return;
			}
			setError(
				wasRefused(err)
					? describeError(err, "Couldn't check the code. Try again.")
					: "The answer got lost. Try again.",
			);
		} finally {
			setBusy(false);
		}
	};

	const another = () => waiting && ask(waiting.email, waiting.toSignIn);

	return { waiting, busy, error, ask, another, confirm, stop };
}
