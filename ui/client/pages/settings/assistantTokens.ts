/**
 * The person's assistants on the wire (docs/mcp.md § The token), those with a
 * token from here and those that signed in, and what one may read and change in
 * words.
 */
import type { Access, Change } from "@/features/assistant-access";
import {
	ApiError,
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

/** Each in words, to follow "it can", in the order they are asked and said. */
const CHANGES: readonly (readonly [Change, string])[] = [
	["write:timer", "start and stop your timer"],
	["write:notes", "leave notes"],
	["write:time", "ask to change your hours"],
];

/** Whether a token may do this. One with no scopes only reads. */
export function may(token: { scopes?: readonly string[] | null }, change: Change): boolean {
	return token.scopes?.includes(change) ?? false;
}

/**
 * What a token may do besides read, to follow its reach: "can leave notes
 * there" for one limited to some projects, whose reach is its changes' too.
 */
export function describeChanges(token: Pick<ApiMcpToken, "scopes" | "project_ids">): string[] {
	const there = token.project_ids ? " there" : "";
	return CHANGES.filter(([change]) => may(token, change)).map(
		([, words]) => `can ${words}${there}`,
	);
}

/**
 * How an assistant is connected. The site is what vouches for the name of one
 * that signed in, which it gave itself; a token's is the person's own. An API
 * older than signing in says nothing, and has tokens only.
 */
export function describeConnection(
	token: Pick<ApiMcpToken, "connected_by" | "client_domain">,
): string {
	if (token.connected_by !== "sign_in") return "Token";
	return token.client_domain
		? `Connected by signing in, from ${token.client_domain}`
		: "Connected by signing in";
}

export async function fetchTokens(): Promise<ApiMcpToken[]> {
	return parseApiResponse(ApiMcpTokenListSchema, await get<unknown>(PATH));
}

export async function revokeToken(id: string): Promise<void> {
	await del(`${PATH}/${id}`);
}

/**
 * Make a token that reads `projectIds`, or every project when null, and that
 * may make `changes` on them.
 *
 * The SPA and the API ship apart, and an older API ignores what it does not
 * know: asked for a limit, it makes a token that reads everything, and asked
 * for the timer, one that only reads. So a token counts only when the answer
 * carries everything that was asked for. One that does not is revoked here and
 * never returned, which leaves nobody holding it. An API that knows scopes but
 * not this one refuses it instead, and then there is no token to revoke.
 */
export async function makeToken({
	name,
	lifetime,
	projectIds,
	changes,
}: Access & { name: string }): Promise<ApiMcpTokenCreated> {
	const body: NewToken = { name, lifetime_days: lifetime };
	if (projectIds) body.project_ids = projectIds;
	if (changes.length > 0) body.scopes = ["read", ...changes];
	let made: ApiMcpTokenCreated;
	try {
		made = parseApiResponse(ApiMcpTokenCreatedSchema, await post<unknown>(PATH, body));
	} catch (error) {
		const refused = refusedChanges(error, body.scopes ?? []);
		throw refused.length > 0 ? new Error(noneMade(notYet(refused))) : error;
	}

	const missing = changes.filter((change) => !may(made, change));
	let unavailable: string;
	let instead: string;
	if (projectIds && !sameIds(projectIds, made.project_ids)) {
		unavailable = "Limiting an assistant to some projects isn't available yet";
		instead = "reads every project";
	} else if (missing.length > 0) {
		unavailable = notYet(missing);
		instead = `can't ${inOneOf(missing)}`;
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
	throw new Error(noneMade(unavailable));
}

/** "start and stop your timer or leave notes". */
function inOneOf(changes: readonly Change[]): string {
	return CHANGES.filter(([change]) => changes.includes(change))
		.map(([, words]) => words)
		.join(" or ");
}

function notYet(changes: readonly Change[]): string {
	return `Letting an assistant ${inOneOf(changes)} isn't available yet`;
}

function noneMade(unavailable: string): string {
	return `${unavailable}, so no token was made. Try again later.`;
}

/** The changes a 422 names among the scopes sent ("scopes.1"), as the API does one it does not know. */
function refusedChanges(
	error: unknown,
	sent: readonly NonNullable<NewToken["scopes"]>[number][],
): Change[] {
	if (!(error instanceof ApiError) || !error.isValidationError()) return [];
	return sent.filter(
		(scope, i): scope is Change =>
			scope !== "read" && (error.fields ?? []).some((f) => f.path === `scopes.${i}`),
	);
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
