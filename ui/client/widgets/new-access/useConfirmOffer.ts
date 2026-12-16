import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { addressesQuery, onToldChange } from "@/features/auth";
import { SELDOM } from "./useNewAccess";

const keyFor = (account: string) => `beats:confirm-address-offered:v1:${account}`;

function wasOffered(account: string): boolean {
	try {
		return window.localStorage.getItem(keyFor(account)) !== null;
	} catch {
		return false;
	}
}

/**
 * The address to offer confirming, once for an account in a browser: the main one
 * of an account from before there were codes, where they can be sent.
 */
export function useConfirmOffer(account: string): { address: string | null; answer: () => void } {
	const { data } = useQuery({ ...addressesQuery(), ...SELDOM });
	const [answered, setAnswered] = useState(() => wasOffered(account));
	// Another tab may have had the answer.
	useEffect(
		() => onToldChange(account, () => setAnswered((was) => was || wasOffered(account))),
		[account],
	);
	const main = data?.sendsMail ? data.addresses?.find((a) => a.main && !a.proved_at) : undefined;
	return {
		address: answered ? null : (main?.address ?? null),
		answer: () => {
			setAnswered(true);
			try {
				window.localStorage.setItem(keyFor(account), "1");
			} catch {
				// Offered again as the app is next opened, then.
			}
		},
	};
}
