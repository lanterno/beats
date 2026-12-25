import { useEffect, useState } from "react";

/** Longer than the gap between the two clicks of a double-click. */
const SETTLE_MS = 500;

/**
 * Whether this page has been in front of the person for a moment, starting over
 * each time it comes back to the front. A site that opened it behind another
 * window can close that one between the two clicks of a double-click it asked
 * for, and the second would land here on a button nobody had seen yet. No header
 * stops that, since nothing is framed.
 */
export function useInView(): boolean {
	const [inView, setInView] = useState(false);

	useEffect(() => {
		let timer: ReturnType<typeof setTimeout> | undefined;
		const look = () => {
			clearTimeout(timer);
			setInView(false);
			if (document.visibilityState === "visible" && document.hasFocus()) {
				timer = setTimeout(() => setInView(true), SETTLE_MS);
			}
		};
		look();
		window.addEventListener("focus", look);
		window.addEventListener("blur", look);
		document.addEventListener("visibilitychange", look);
		return () => {
			clearTimeout(timer);
			window.removeEventListener("focus", look);
			window.removeEventListener("blur", look);
			document.removeEventListener("visibilitychange", look);
		};
	}, []);

	return inView;
}
