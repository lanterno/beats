/**
 * What the Assistants section hands a person to paste into an assistant
 * (docs/mcp.md): the server's URL, carrying their timezone, the command that
 * adds it to Claude Code, and an example of when to run the timer.
 */
import { APP_NAME } from "@/shared/config";

/**
 * The MCP server's URL for this API, with `tz=` so the person's days are
 * their own. Encoded, because `Etc/GMT+1` would otherwise arrive as
 * `Etc/GMT 1`; the slash is left readable, which a query value allows.
 */
export function mcpServerUrl(api: string, tz: string): string {
	const zone = encodeURIComponent(tz).replace(/%2F/g, "/");
	return `${api.replace(/\/+$/, "")}/api/mcp?tz=${zone}`;
}

/** The one line that adds the server to Claude Code, the token in its header. */
export function claudeCodeCommand(url: string, token: string): string {
	return `claude mcp add --transport http lifepete "${url}" --header "Authorization: Bearer ${token}"`;
}

/**
 * What a person could write into their assistant's own instructions, for one
 * that may start and stop the timer. Only an example: they set the rules.
 */
export const TIMER_INSTRUCTIONS = `When I say I am starting work, start my ${APP_NAME} timer on this repository's project. Stop it when I say I am done. Never start or stop it on your own.`;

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
