/** The browser, as the extension's pages use it. */
import { useEffect, useState } from "react";
import { TARGET } from "../config.ts";
import type { Answer, Ask, Stored } from "../messages.ts";

export function ask(message: Ask): Promise<Answer> {
	return chrome.runtime.sendMessage<Ask, Answer>(message);
}

/** The named parts of what the background has stored, as they change.
 * Undefined until they are read. */
export function useStored<K extends keyof Stored>(...keys: K[]): Pick<Stored, K> | undefined {
	const [stored, setStored] = useState<Pick<Stored, K>>();
	const wanted = keys.join();
	useEffect(() => {
		const names = wanted.split(",") as K[];
		const read = async () => setStored(await chrome.storage.local.get<Pick<Stored, K>>(names));
		const changed = (changes: object) => {
			if (names.some((name) => name in changes)) void read();
		};
		void read();
		chrome.storage.local.onChanged.addListener(changed);
		return () => chrome.storage.local.onChanged.removeListener(changed);
	}, [wanted]);
	return stored;
}

/** The time now, every second, and only while something counts. */
export function useNow(counting: boolean): number {
	const [now, setNow] = useState(Date.now);
	useEffect(() => {
		setNow(Date.now());
		if (!counting) return;
		const id = setInterval(() => setNow(Date.now()), 1000);
		return () => clearInterval(id);
	}, [counting]);
	return now;
}

/** "Chrome on Linux": how this browser is listed among the paired devices. */
export async function browserName(): Promise<string> {
	const names: Record<string, string> = {
		mac: "Mac",
		win: "Windows",
		linux: "Linux",
		cros: "ChromeOS",
	};
	const { os } = await chrome.runtime.getPlatformInfo();
	// Edge runs the Chrome build, and says so in its user agent alone.
	const chromium = /\bEdg\//.test(navigator.userAgent) ? "Edge" : "Chrome";
	const browser = TARGET === "firefox" ? "Firefox" : chromium;
	return names[os] ? `${browser} on ${names[os]}` : browser;
}
