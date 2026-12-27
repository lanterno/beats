import { useSyncExternalStore } from "react";

/** Tailwind's `sm`: under it a table of several columns has no room. */
const NARROW = "(max-width: 639.98px)";

/** Whether the window is a phone's, held upright. */
export function useNarrow(): boolean {
	return useSyncExternalStore(
		(changed) => {
			const query = window.matchMedia(NARROW);
			query.addEventListener("change", changed);
			return () => query.removeEventListener("change", changed);
		},
		() => window.matchMedia(NARROW).matches,
	);
}
