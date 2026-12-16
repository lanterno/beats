import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type WayIn, waysInQuery } from "@/features/auth";
import { SELDOM } from "./useNewAccess";

export type GoingWay = WayIn & { goes_at: string };

/**
 * The ways in whose removal waits. Hiding them lasts until the app is opened
 * again, and is stored nowhere: whoever asked for it may have used this browser,
 * and the person has only these days to hear of it.
 */
export function useGoing(): { going: GoingWay[]; hide: () => void } {
	const { data: ways = [] } = useQuery({ ...waysInQuery(), ...SELDOM });
	const [hidden, setHidden] = useState<string[]>([]);
	const going = ways.filter(
		(way): way is GoingWay => way.goes_at !== null && !hidden.includes(asked(way)),
	);
	return { going, hide: () => setHidden((held) => [...held, ...going.map(asked)]) };
}

/** Asked for anew, it is said anew. */
const asked = (way: WayIn) => `${way.kind} ${way.id} ${way.goes_at}`;
