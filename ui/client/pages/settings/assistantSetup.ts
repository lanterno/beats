/**
 * What the Assistants section hands a person to paste into an assistant
 * (docs/mcp.md): the address to sign in at, or the server's URL for a token,
 * carrying their timezone; the command that adds either to Claude Code; and an
 * example of when to run the timer, leave notes and ask for a change to their
 * hours.
 */
import { APP_NAME, config } from "@/shared/config";
import { may } from "./assistantTokens";

/**
 * The address an assistant signs in at, or null where none can: an API that is
 * older than signing in, or is reached over plain http, which no client would
 * send a code over. It is read off the document a client reads first, so the
 * page offers what the API does and shows the one address a client accepts.
 *
 * A bare fetch, and not the API client: an older API answers 401 to a path it
 * does not know, which there would end the person's session. A server that
 * answers any path with the app's own page is no yes either.
 */
export async function fetchSignInAddress(): Promise<string | null> {
	try {
		const response = await fetch(
			`${config.apiBaseUrl}/.well-known/oauth-protected-resource/api/mcp`,
		);
		if (!response.ok) return null;
		const { resource } = await response.json();
		return typeof resource === "string" ? resource : null;
	} catch {
		return null;
	}
}

/** The one line that adds the server to Claude Code, to sign in from there. */
export function claudeCodeSignInCommand(address: string): string {
	return `claude mcp add --transport http lifepete ${address}`;
}

/**
 * The MCP server's URL for this API, with `tz=` so the person's days are
 * their own. Encoded, because `Etc/GMT+1` would otherwise arrive as
 * `Etc/GMT 1`; the slash is left readable, which a query value allows.
 */
export function mcpServerUrl(api: string, tz: string): string {
	const zone = encodeURIComponent(tz).replace(/%2F/g, "/");
	return `${api.replace(/\/+$/, "")}/api/mcp?tz=${zone}`;
}

/** The same for a token, in its header. */
export function claudeCodeCommand(url: string, token: string): string {
	return `claude mcp add --transport http lifepete "${url}" --header "Authorization: Bearer ${token}"`;
}

const TIMER_INSTRUCTIONS = `When I say I am starting work, start my ${APP_NAME} timer on this repository's project. Stop it when I say I am done. Never start or stop it on your own.`;

const NOTE_INSTRUCTIONS = `When we start, read the ${APP_NAME} notes on this repository's project. When we finish a piece of work, leave one: what was done, where it stands, what comes next.`;

const TIME_INSTRUCTIONS = `When I tell you about work I forgot to track, a day off or my plan for a week, ask for it in ${APP_NAME} and give me the link to approve. Never ask for anything I did not tell you to.`;

/**
 * What a person could write into their assistant's own instructions, for what
 * this token may do; null for one that only reads. Only an example: they set
 * the rules.
 */
export function exampleInstructions(token: { scopes?: readonly string[] | null }): string | null {
	const parts: string[] = [];
	if (may(token, "write:timer")) parts.push(TIMER_INSTRUCTIONS);
	if (may(token, "write:notes")) parts.push(NOTE_INSTRUCTIONS);
	if (may(token, "write:time")) parts.push(TIME_INSTRUCTIONS);
	return parts.length > 0 ? parts.join("\n\n") : null;
}

/**
 * When a token just made stops working, in the terms of the list beside it:
 * UTC days, so the two never name different dates for one token. The
 * lifetime's last day, with `orIdle` when the 90 days' idle rule could end it
 * sooner, which it can only under a longer lifetime. Null from an API older
 * than lifetimes, which sends neither date: the SPA and the API ship apart.
 */
export function tokenEnd(made: {
	expires_at?: string | null;
	expires_on?: string | null;
}): { day: string; orIdle: boolean } | null {
	const lifetimeEnds = made.expires_at?.slice(0, 10);
	if (!lifetimeEnds || !made.expires_on) return null;
	return { day: lifetimeEnds, orIdle: made.expires_on < lifetimeEnds };
}
