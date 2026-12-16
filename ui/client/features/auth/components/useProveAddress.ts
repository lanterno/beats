import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError, describeError } from "@/shared/api";
import { sessionAccountId } from "@/shared/session";
import { getCurrentUser, proveAddress, sendAddressCode } from "../api/authApi";
import { waysInChanged } from "../api/queries";
import { type CodeWaiting, keptInThisTab } from "../lib/codeWaiting";
import { rememberOwn } from "../lib/told";

interface AddressWaiting extends CodeWaiting {
	/** Whose it is: the tab may be signed in to another account by now. */
	account: string;
}

const kept = keptInThisTab<AddressWaiting>("beats.address");
const waitingHere = () => {
	const waiting = kept.read();
	return waiting?.account === sessionAccountId() ? waiting : null;
};

const wasRefused = (err: unknown) => err instanceof ApiError && err.statusCode < 500;
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

/**
 * An address shown to be the person's with a code sent to it, across a reload.
 * `freshly` is `useFreshSignIn`'s, since asking for the code takes a recent sign-in.
 */
export function useProveAddress(
	freshly: <T>(call: () => Promise<T>) => Promise<T | null>,
	onProved: (address: string) => void,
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

	/** Whether the account has it, whatever this tab was answered. */
	const isThere = async (address: string): Promise<boolean> => {
		const addresses = await getCurrentUser().then(
			(user) => user.addresses ?? [],
			() => [],
		);
		const there = addresses.find((a) => a.proved_at && same(a.address, address));
		if (!there?.proved_at) return false;
		rememberOwn("address", there.proved_at);
		await waysInChanged(cache);
		return true;
	};

	/** Mail a code to it, or another one. True once it went. */
	const ask = async (address: string): Promise<boolean> => {
		const account = sessionAccountId();
		if (busy || !account) return false;
		setBusy(true);
		setError(null);
		try {
			const sent = await freshly(() => sendAddressCode(address));
			if (!sent) return false;
			const askedAt = Date.now();
			const next = {
				account,
				ticket: sent.ticket,
				email: address,
				askedAt,
				resendAt: askedAt + sent.resend_in_seconds * 1000,
			};
			kept.keep(next);
			setWaiting(next);
			return true;
		} catch (err) {
			setError(
				waiting && !wasRefused(err)
					? "The answer got lost. If another code comes, it won't work here: send one more."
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
			const { proved_at } = await proveAddress(waiting.ticket, code);
			// Before the account is read again, which the notice of a new one reads too.
			rememberOwn("address", proved_at);
			stop();
			// Before that read too, which would show an empty form meanwhile.
			onProved(waiting.email);
			await waysInChanged(cache);
		} catch (err) {
			// The code is spent by a right answer, and the answer may have been lost.
			const spent = !wasRefused(err) || (err instanceof ApiError && err.code === "CODE_EXPIRED");
			if (spent && (await isThere(waiting.email))) {
				stop();
				onProved(waiting.email);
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

	return { waiting, busy, error, ask, confirm, stop };
}
