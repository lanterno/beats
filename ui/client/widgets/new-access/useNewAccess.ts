import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { apiKeysQuery } from "@/features/api-keys";
import { assistantsQuery } from "@/features/assistant-access";
import {
	type AccessKind,
	addressesQuery,
	appsThoughtOn,
	linkedSignInsQuery,
	onToldChange,
	passkeysQuery,
	readOwn,
	readTold,
	secondFactorQuery,
	type WayIn,
	waysInQuery,
	withAppsOff,
	writeTold,
} from "@/features/auth";
import {
	type Access,
	addedAt,
	fromAddress,
	fromApp,
	fromAssistant,
	fromKey,
	fromLink,
	fromPasskey,
	saidOnce,
} from "./access";

const DAY = 24 * 60 * 60_000;
/** How far back a browser with no memory of the account looks. */
const RECENT = 14 * DAY;
/** Once as the app opens; a tab left open for days reads again on coming back to it. */
export const SELDOM = { staleTime: DAY, refetchOnWindowFocus: true };

const KINDS: AccessKind[] = ["assistant", "key", "passkey", "link", "address", "app"];
const byKind = <T>(of: (kind: AccessKind) => T): Record<AccessKind, T> => ({
	assistant: of("assistant"),
	key: of("key"),
	passkey: of("passkey"),
	link: of("link"),
	address: of("address"),
	app: of("app"),
});
/** An address is listed as the person wrote it, so it goes by its moment, as it does there. */
const isSame = (a: Access, way: WayIn) =>
	a.way?.kind === way.kind &&
	(way.kind === "address" ? a.id === way.added_at : a.way.id === way.id);

/** What the API has answered so far: a kind is missing until it has, or if it can't. */
type Connected = Record<AccessKind, Access[] | undefined>;

/**
 * The assistants, API keys, passkeys, linked sign-ins, addresses and authenticator app
 * of the account this browser has not told the person of, the newest first, and the way to
 * say they have been told. One that can't be read is left for another time and hides no other.
 */
export function useNewAccess(account: string): {
	added: Access[];
	/** The authenticator app this browser knew is off, and nobody here turned it off. */
	appOff: boolean;
	/** Whether the API has answered for every kind, so that none of it is news. */
	read: boolean;
	/** One of them that is the account's last way in, which the API won't remove. */
	onlyWayIn: Access | null;
	dismiss: () => void;
} {
	const { data: assistants } = useQuery({ ...assistantsQuery(), ...SELDOM });
	const { data: keys } = useQuery({ ...apiKeysQuery(), ...SELDOM });
	const { data: passkeys } = useQuery({ ...passkeysQuery(), ...SELDOM });
	const { data: links } = useQuery({ ...linkedSignInsQuery(), ...SELDOM });
	const { data: owned } = useQuery({ ...addressesQuery(), ...SELDOM });
	const { data: ways } = useQuery({ ...waysInQuery(), ...SELDOM });
	const { data: app, dataUpdatedAt: appReadAt } = useQuery({ ...secondFactorQuery(), ...SELDOM });
	const connected = useMemo<Connected>(
		() => ({
			assistant: assistants?.map(fromAssistant),
			// None, from an API older than they are.
			key: keys === undefined ? undefined : (keys ?? []).map(fromKey),
			passkey: passkeys?.map(fromPasskey),
			link: links?.map(fromLink),
			address: owned?.addresses?.flatMap(fromAddress),
			// None, from an API older than it is.
			app: app === undefined ? undefined : app ? fromApp(app) : [],
		}),
		[assistants, keys, passkeys, links, owned, app],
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

	const added = saidOnce(
		KINDS.flatMap((kind) => {
			const known = told[kind];
			return known ? (connected[kind] ?? []).filter((a) => !known.includes(a.id)) : [];
		}),
	).sort((a, b) => addedAt(b) - addedAt(a));
	const only = ways?.find((way) => way.only);
	// Not by an answer from before it was turned on, which another tab may still have.
	const gone = appsThoughtOn(told.app ?? []).filter((since) => Date.parse(since) < appReadAt);
	const appOff = Boolean(app && !app.on_since && gone.length > 0);
	return {
		added,
		appOff,
		read: KINDS.every((kind) => connected[kind] && told[kind]),
		onlyWayIn: (only && added.find((a) => isSame(a, only))) ?? null,
		// Added to what is stored by now: another tab may have remembered one that
		// this tab's list, up to a day old, does not have.
		dismiss: () => {
			// Only once it was on show, which it isn't while there is something added.
			if (appOff && added.length === 0) {
				const ids = withAppsOff(readTold("app", account) ?? told.app ?? []);
				setTold((held) => ({ ...held, app: ids }));
				writeTold("app", account, ids);
			}
			for (const kind of new Set(added.map((a) => a.kind))) {
				const shown = added
					.filter((a) => a.kind === kind)
					.flatMap((a) => (a.also ? [a.id, a.also] : [a.id]));
				const ids = [...(readTold(kind, account) ?? told[kind] ?? []), ...shown];
				setTold((held) => ({ ...held, [kind]: ids }));
				writeTold(kind, account, ids);
			}
		},
	};
}
