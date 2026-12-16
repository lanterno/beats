import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { secondFactorQuery, type WayIn, waysInQuery } from "@/features/auth";
import { SELDOM } from "./useNewAccess";

export type GoingWay = WayIn & { goes_at: string };

/**
 * The ways in whose removal waits, and when the authenticator app goes off if that
 * waits too. Hiding them lasts until the app is opened
 * again, and is stored nowhere: whoever asked for it may have used this browser,
 * and the person has only these days to hear of it.
 */
export function useGoing(): { going: GoingWay[]; appGoesAt: string | null; hide: () => void } {
	const { data: ways = [] } = useQuery({ ...waysInQuery(), ...SELDOM });
	const { data: app } = useQuery({ ...secondFactorQuery(), ...SELDOM });
	const [hidden, setHidden] = useState<string[]>([]);
	const going = ways.filter(
		(way): way is GoingWay => way.goes_at !== null && !hidden.includes(asked(way)),
	);
	const appGoesAt = app?.goes_at && !hidden.includes(app.goes_at) ? app.goes_at : null;
	return {
		going,
		appGoesAt,
		hide: () => setHidden((held) => [...held, ...going.map(asked), appGoesAt ?? ""]),
	};
}

/** Asked for anew, it is said anew. */
const asked = (way: WayIn) => `${way.kind} ${way.id} ${way.goes_at}`;
