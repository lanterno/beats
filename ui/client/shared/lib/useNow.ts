/**
 * The wall clock as state, re-read every `everyMs`, so whatever reads it
 * renders again as time passes: a duration that counts up, a sentence
 * about an instant that may have passed. With `enabled` false nothing
 * ticks, and the clock is re-read once it turns true again.
 */

import { useEffect, useState } from "react";

const MINUTE_MS = 60_000;
const thisMinute = () => Math.floor(Date.now() / MINUTE_MS) * MINUTE_MS;

/** The wall clock, re-read every `everyMs`; for a duration that counts up. */
export function useNow(everyMs = 30_000, { enabled = true }: { enabled?: boolean } = {}): number {
	const [now, setNow] = useState(() => Date.now());
	useEffect(() => {
		if (!enabled) return;
		setNow(Date.now());
		const id = setInterval(() => setNow(Date.now()), everyMs);
		return () => clearInterval(id);
	}, [everyMs, enabled]);
	return now;
}

/**
 * The wall clock to the whole minute, read again as each one begins. For figures in several
 * places that have to agree: they all move at the same moment.
 */
export function useMinute({ enabled = true }: { enabled?: boolean } = {}): number {
	const [minute, setMinute] = useState(thisMinute);
	useEffect(() => {
		if (!enabled) return;
		let id: ReturnType<typeof setTimeout>;
		const read = () => {
			setMinute(thisMinute());
			id = setTimeout(read, MINUTE_MS - (Date.now() % MINUTE_MS));
		};
		read();
		return () => clearTimeout(id);
	}, [enabled]);
	return minute;
}
