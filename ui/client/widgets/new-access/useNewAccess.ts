import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { assistantsQuery } from "@/features/assistant-access";
import {
	type AccessKind,
	addressesQuery,
	linkedSignInsQuery,
	onToldChange,
	passkeysQuery,
	readOwn,
	readTold,
	waysInQuery,
	writeTold,
} from "@/features/auth";
import { type Access, addedAt, fromAddress, fromAssistant, fromLink, fromPasskey } from "./access";

const DAY = 24 * 60 * 60_000;
/** How far back a browser with no memory of the account looks. */
const RECENT = 14 * DAY;
/** Once as the app opens; a tab left open for days reads again on coming back to it. */
export const SELDOM = { staleTime: DAY, refetchOnWindowFocus: true };

const KINDS: AccessKind[] = ["assistant", "passkey", "link", "address"];
const byKind = <T>(of: (kind: AccessKind) => T): Record<AccessKind, T> => ({
	assistant: of("assistant"),
	passkey: of("passkey"),
	link: of("link"),
	address: of("address"),
});
/** What the API has answered so far: a kind is missing until it has, or if it can't. */
type Connected = Record<AccessKind, Access[] | undefined>;

/**
 * The assistants, passkeys, linked sign-ins and addresses of the account this browser
 * has not told the person of, the newest first, and the way to say they have been
 * told. One that can't be read is left for another time and hides no other.
 */
export function useNewAccess(account: string): {
	added: Access[];
	/** Whether the API has answered for every kind, so that none of it is news. */
	read: boolean;
	/** One of them that is the account's last way in, which the API won't remove. */
	onlyWayIn: Access | null;
	dismiss: () => void;
} {
	const { data: assistants } = useQuery({ ...assistantsQuery(), ...SELDOM });
	const { data: passkeys } = useQuery({ ...passkeysQuery(), ...SELDOM });
	const { data: links } = useQuery({ ...linkedSignInsQuery(), ...SELDOM });
	const { data: owned } = useQuery({ ...addressesQuery(), ...SELDOM });
	const { data: ways } = useQuery({ ...waysInQuery(), ...SELDOM });
	const connected = useMemo<Connected>(
		() => ({
			assistant: assistants?.map(fromAssistant),
			passkey: passkeys?.map(fromPasskey),
			link: links?.map(fromLink),
			address: owned?.addresses?.flatMap(fromAddress),
		}),
		[assistants, passkeys, links, owned],
	);

	// Held here as well as stored, so that a dismissal counts where storage fails.
	const [told, setTold] = useState(() => byKind((kind) => readTold(kind, account)));
	useEffect(
		() =>
			onToldChange(account, () =>
				setTold((held) => byKind((kind) => readTold(kind, account) ?? held[kind])),
			),
		[account],
	);

	// With nothing to compare with, the older ones are taken as known, and the
	// recent ones stay news until they are dismissed, however long that takes. The
	// way in the account was made with is no exception where it wasn't made here:
	// the oldest there is need not be it, since a stranger may have removed it.
	useEffect(() => {
		for (const kind of KINDS) {
			const all = connected[kind];
			if (told[kind] !== null || !all) continue;
			const known = all.filter((a) => Date.now() - addedAt(a) > RECENT).map((a) => a.id);
			const ids = [...known, ...readOwn(kind, account)];
			setTold((held) => ({ ...held, [kind]: ids }));
			writeTold(kind, account, ids);
		}
	}, [account, told, connected]);

	const added = KINDS.flatMap((kind) => {
		const known = told[kind];
		return known ? (connected[kind] ?? []).filter((a) => !known.includes(a.id)) : [];
	}).sort((a, b) => addedAt(b) - addedAt(a));
	const only = ways?.find((way) => way.only);
	return {
		added,
		read: KINDS.every((kind) => connected[kind] && told[kind]),
		onlyWayIn:
			(only && added.find((a) => a.way?.kind === only.kind && a.way.id === only.id)) ?? null,
		// Added to what is stored by now: another tab may have remembered one that
		// this tab's list, up to a day old, does not have.
		dismiss: () => {
			for (const kind of new Set(added.map((a) => a.kind))) {
				const shown = added.filter((a) => a.kind === kind).map((a) => a.id);
				const ids = [...(readTold(kind, account) ?? told[kind] ?? []), ...shown];
				setTold((held) => ({ ...held, [kind]: ids }));
				writeTold(kind, account, ids);
			}
		},
	};
}
