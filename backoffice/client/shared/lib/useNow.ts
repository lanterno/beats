import { useEffect, useReducer } from "react";

/** The time, and a new drawing of whatever reads it each `ms`: for a page that
 * says how old something is, or that it is fresh, while nothing else changes.
 * A computer that slept, or a page in the back, has timers that stood still,
 * so coming back to the front draws it at once. */
export function useNow(ms: number): Date {
	const [, draw] = useReducer((times: number) => times + 1, 0);
	useEffect(() => {
		const timer = setInterval(draw, ms);
		document.addEventListener("visibilitychange", draw);
		window.addEventListener("focus", draw);
		return () => {
			clearInterval(timer);
			document.removeEventListener("visibilitychange", draw);
			window.removeEventListener("focus", draw);
		};
	}, [ms]);
	return new Date();
}
