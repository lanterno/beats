/**
 * Today's local calendar day as 'YYYY-MM-DD', for a page that stays open past
 * midnight: it is looked at every half minute, and only a new day renders again.
 */

import { useEffect, useState } from "react";
import { todayIso } from "./date";

export function useToday(): string {
	const [today, setToday] = useState(todayIso);
	useEffect(() => {
		const id = setInterval(() => setToday(todayIso()), 30_000);
		return () => clearInterval(id);
	}, []);
	return today;
}
