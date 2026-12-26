import { useState } from "react";
import { useSessionUserKey } from "@/shared/session";

const keyFor = (account: string) => `beats:made-with:v1:${account}`;

/**
 * Whether what the person hands on, a client's report or a printed month, says at its foot
 * which app made it. One choice for both, on until it is switched off, and remembered in this
 * browser. A report link keeps the choice it was made with.
 */
export function useMadeWith(): [boolean, (next: boolean) => void] {
	const account = useSessionUserKey();
	const [changed, setChanged] = useState<boolean>();
	let kept = true;
	try {
		kept = !account || window.localStorage.getItem(keyFor(account)) !== "no";
	} catch {
		// Nothing to be read is nothing chosen.
	}
	const change = (next: boolean) => {
		setChanged(next);
		if (!account) return;
		try {
			window.localStorage.setItem(keyFor(account), next ? "yes" : "no");
		} catch {
			// It holds for this page, then.
		}
	};
	return [changed ?? kept, change];
}
