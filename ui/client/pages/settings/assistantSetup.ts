/**
 * What the Assistants section hands a person to paste into an assistant
 * (docs/mcp.md): the server's URL, carrying their timezone, and the command
 * that adds it to Claude Code.
 */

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
