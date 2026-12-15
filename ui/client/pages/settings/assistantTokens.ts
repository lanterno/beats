/**
 * Assistant tokens on the wire (docs/mcp.md § The token), and what one may
 * read and change in words.
 */
import {
	type ApiMcpToken,
	type ApiMcpTokenCreated,
	ApiMcpTokenCreatedSchema,
	ApiMcpTokenListSchema,
	del,
	get,
	parseApiResponse,
	post,
	type Schemas,
} from "@/shared/api";

const PATH = "/api/account/mcp-tokens";

type NewToken = Schemas["McpTokenCreate"];
export type Lifetime = NewToken["lifetime_days"];

const TIMER = "write:timer";

/** Whether a token may start and stop the timer. One with no scopes only reads. */
export function changesTimer(token: { scopes?: readonly string[] | null }): boolean {
	return token.scopes?.includes(TIMER) ?? false;
}

export async function fetchTokens(): Promise<ApiMcpToken[]> {
	return parseApiResponse(ApiMcpTokenListSchema, await get<unknown>(PATH));
}

export async function revokeToken(id: string): Promise<void> {
	await del(`${PATH}/${id}`);
}

/**
 * Make a token that reads `projectIds`, or every project when null, and that
 * may start and stop the timer on them when `timer` is set.
 *
 * The SPA and the API ship apart, and an older API ignores what it does not
 * know: asked for a limit, it makes a token that reads everything, and asked
 * for the timer, one that only reads. So a token counts only when the answer
 * carries what was asked for. One that does not is revoked here and never
 * returned, which leaves nobody holding it.
 */
export async function makeToken({
	name,
	lifetime,
	projectIds,
	timer,
}: {
	name: string;
	lifetime: Lifetime;
	projectIds: string[] | null;
	timer: boolean;
}): Promise<ApiMcpTokenCreated> {
	const body: NewToken = { name, lifetime_days: lifetime };
	if (projectIds) body.project_ids = projectIds;
	if (timer) body.scopes = ["read", TIMER];
	const made = parseApiResponse(ApiMcpTokenCreatedSchema, await post<unknown>(PATH, body));

	let unavailable: string;
	let instead: string;
	if (projectIds && !sameIds(projectIds, made.project_ids)) {
		unavailable = "Limiting an assistant to some projects isn't available yet";
		instead = "reads every project";
	} else if (timer && !changesTimer(made)) {
		unavailable = "Letting an assistant start and stop your timer isn't available yet";
		instead = "only reads";
	} else {
		return made;
	}
	try {
		await revokeToken(made.id);
	} catch {
		throw new Error(
			`${unavailable}. The token made for ${name} ${instead} and couldn't be revoked: revoke it in the list.`,
		);
	}
	throw new Error(`${unavailable}, so no token was made. Try again later.`);
}

function sameIds(asked: string[], answered: string[] | null | undefined): boolean {
	if (!answered) return false;
	const given = new Set(answered);
	return given.size === new Set(asked).size && asked.every((id) => given.has(id));
}

/**
 * What a token reads. `names` holds the projects whose names are known, and
 * `complete` says that is all of them, archived included: until then an id
 * with no name is counted, and only after it is the project said to be gone
 * (deleted, or left with its organisation), which the token reads no more.
 */
export function describeReach(
	projectIds: readonly string[] | null | undefined,
	names: ReadonlyMap<string, string>,
	complete: boolean,
): string {
	if (!projectIds) return "Reads every project";
	const known = projectIds.flatMap((id) => names.get(id) ?? []);
	const rest = projectIds.length - known.length;
	if (rest === 0) return `Reads ${inWords(known)}`;
	if (!complete) {
		return known.length === 0
			? `Reads ${rest === 1 ? "one project" : `${rest} projects`}`
			: `Reads ${inWords([...known, `${rest} more`])}`;
	}
	if (known.length === 0) {
		return `Reads nothing: its ${rest === 1 ? "project is" : "projects are"} gone`;
	}
	const gone = rest === 1 ? "one project that is gone" : `${rest} projects that are gone`;
	return `Reads ${inWords([...known, gone])}`;
}

function inWords(parts: string[]): string {
	if (parts.length < 2) return parts.join("");
	return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}
