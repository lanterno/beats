/**
 * Where the web app is: the address somebody set, else the one the daemon was
 * paired with, which it tells on /health since v0.10.0. Undefined when neither
 * says so, and then nothing is opened: the page's address holds the folder's
 * path, which is no business of a server the daemon does not belong to.
 */
export function webUrl(set: string | undefined, health: unknown): string | undefined {
	const told = (health as { web_url?: unknown } | null)?.web_url;
	const page = typeof told === "string" && /^https?:\/\//.test(told) ? told : undefined;
	return set?.trim() || page;
}
