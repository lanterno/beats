/**
 * Read/write a single filter as React state, kept behind the `#` of the address.
 *
 * There the browser keeps it to itself: a filter can be a folder's full path, and
 * whoever delivers the page reads the rest of the address (PRIVACY.md, *The
 * website*). An older link, or an older daemon or editor extension, has them in
 * the query: they are read too, and moved.
 *
 * Returns the same shape as `useState<string | undefined>`. Setting to
 * `undefined` (or empty string) deletes the param from the URL so it
 * stays minimal. Updates use `replaceState` (no history
 * entry per click) — the back button shouldn't be the way to clear a
 * filter, the user has the dismiss pill for that.
 *
 * Why not pull react-router's `useSearchParams`: this hook works in any
 * component (including ones rendered outside a Router context, e.g. in
 * Vitest specs) and gives us the exact `[value, setValue]` shape we
 * already use elsewhere. It does subscribe to history events so two
 * components reading the same param stay in sync.
 */
import { useCallback, useEffect, useState } from "react";

function readParams(): URLSearchParams {
	const params = new URLSearchParams(window.location.search);
	for (const [key, value] of new URLSearchParams(window.location.hash.slice(1))) {
		params.set(key, value);
	}
	return params;
}

function writeParams(params: URLSearchParams): void {
	const kept = params.toString();
	const url = `${window.location.pathname}${kept ? `#${kept}` : ""}`;
	window.history.replaceState(window.history.state, "", url);
}

const readParam = (key: string): string | undefined => readParams().get(key) ?? undefined;

export function useUrlParam(
	key: string,
): [string | undefined, (value: string | undefined) => void] {
	const [value, setValue] = useState<string | undefined>(() => readParam(key));

	useEffect(() => {
		if (window.location.search) writeParams(readParams());
		// Sync when the URL changes via back/forward or another hook on the
		// same key. We DON'T listen for "pushstate" — that fires on our own
		// writes too and would create a feedback loop.
		const onPop = () => setValue(readParam(key));
		window.addEventListener("popstate", onPop);
		return () => window.removeEventListener("popstate", onPop);
	}, [key]);

	const update = useCallback(
		(next: string | undefined) => {
			setValue(next);
			const params = readParams();
			if (next === undefined || next === "") params.delete(key);
			else params.set(key, next);
			writeParams(params);
		},
		[key],
	);

	return [value, update];
}
