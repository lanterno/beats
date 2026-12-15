import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { ApiMcpToken } from "@/shared/api";
import { parseUtcIso } from "@/shared/lib";
import { assistantsQuery } from "./assistants";
import { onToldChange, readTold, writeTold } from "./told";

const DAY = 24 * 60 * 60_000;
/** How far back a browser with no memory of the account looks. */
const RECENT = 14 * DAY;

/**
 * The account's assistants this browser has not told the person of, the newest
 * first, and the way to say they have been told. Read once as the app opens; a
 * tab left open for days reads again on coming back to it, once a day at most.
 */
export function useNewAssistants(account: string): {
	assistants: ApiMcpToken[];
	dismiss: () => void;
} {
	const { data: connected } = useQuery({
		...assistantsQuery(),
		staleTime: DAY,
		refetchOnWindowFocus: true,
	});
	// Held here as well as stored, so that a dismissal counts where storage fails.
	const [told, setTold] = useState(() => readTold(account));
	useEffect(
		() => onToldChange(account, () => setTold((held) => readTold(account) ?? held)),
		[account],
	);

	// With nothing to compare with, the older ones are taken as known, and the
	// recent ones stay news until they are dismissed, however long that takes.
	useEffect(() => {
		if (told !== null || !connected) return;
		const older = connected
			.filter((a) => Date.now() - parseUtcIso(a.created_at).getTime() > RECENT)
			.map((a) => a.id);
		setTold(older);
		writeTold(account, older);
	}, [account, told, connected]);

	// The API lists the oldest first.
	const assistants =
		told && connected ? connected.filter((a) => !told.includes(a.id)).reverse() : [];
	return {
		assistants,
		// Added to what is stored by now: another tab may have remembered one that
		// this tab's list, up to a day old, does not have.
		dismiss: () => {
			const ids = [...(readTold(account) ?? told ?? []), ...assistants.map((a) => a.id)];
			setTold(ids);
			writeTold(account, ids);
		},
	};
}
