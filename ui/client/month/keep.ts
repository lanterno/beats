/** The sheet in this browser: read once, written at every change, followed across tabs. */
import { useCallback, useEffect, useState } from "react";
import { EMPTY, readSheet, type Sheet } from "./model";

const KEY = "month-sheet";

function read(): Sheet {
	try {
		return readSheet(localStorage.getItem(KEY) ?? "") ?? EMPTY;
	} catch {
		return EMPTY;
	}
}

export function useSheet() {
	const [sheet, setSheet] = useState(read);
	const [refused, setRefused] = useState(false);

	useEffect(() => {
		const changed = (e: StorageEvent) => {
			if (e.key === KEY || e.key === null) setSheet(read());
		};
		window.addEventListener("storage", changed);
		return () => window.removeEventListener("storage", changed);
	}, []);

	const keep = useCallback((next: Sheet) => {
		setSheet(next);
		try {
			localStorage.setItem(KEY, JSON.stringify(next));
			setRefused(false);
			// Asks the browser not to clear it when space runs short. Most answer without a question.
			void navigator.storage?.persist?.();
		} catch {
			setRefused(true);
		}
	}, []);

	return { sheet, keep, refused };
}

export function download(sheet: Sheet, name: string): void {
	const url = URL.createObjectURL(new Blob([JSON.stringify(sheet)], { type: "application/json" }));
	Object.assign(document.createElement("a"), { href: url, download: name }).click();
	setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** One more for this week's count of a link, and nothing about who pressed it. */
export function pressed(link: "account" | "german" | "phone", language: string): void {
	void fetch(`${import.meta.env.VITE_API_URL ?? "http://localhost:7999"}/api/sheet-presses`, {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ link, language }),
		credentials: "omit",
		// The account's link leaves the page.
		keepalive: true,
	}).catch(() => {});
}
