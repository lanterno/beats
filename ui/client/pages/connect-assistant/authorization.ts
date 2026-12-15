/**
 * An assistant's request to be let in, on the wire (docs/mcp.md). Every call
 * sends the query string of this page's address as it came, so that what the API
 * judges is what the assistant sent and nothing this page made of it.
 */
import { z } from "zod";
import type { Access } from "@/features/assistant-access";
import { parseApiResponse, post, type Schemas } from "@/shared/api";
import { isLoopbackUrl } from "@/shared/config";
import { browserTimeZone } from "@/shared/lib";

const PATH = "/api/oauth/authorization";

const CheckedSchema = z.object({
	client_name: z.string(),
	client_domain: z.string(),
	redirect_host: z.string(),
	redirect_is_local: z.boolean(),
	scopes: z.array(z.string()),
	// Both set when there is nothing to decide, only to send the assistant back
	// what is wrong with its request.
	redirect_to: z.string().nullish(),
	error: z.string().nullish(),
});
export type CheckedRequest = z.infer<typeof CheckedSchema>;

const AnswerSchema = z.object({ redirect_to: z.string() });

/** Who asks, for what, and where the answer goes. Writes nothing. */
export async function checkRequest(query: string): Promise<CheckedRequest> {
	return parseApiResponse(CheckedSchema, await post<unknown>(`${PATH}/check`, { query }));
}

/** Let it in, to what was chosen. Answers the address to go to. */
export async function approveRequest(query: string, access: Access): Promise<string> {
	const body: Schemas["AuthorizationApproval"] = {
		query,
		lifetime_days: access.lifetime,
		scopes: ["read", ...access.changes],
		project_ids: access.projectIds,
		tz: browserTimeZone(),
	};
	return answerOf(await post<unknown>(`${PATH}/approve`, body));
}

/** Say no. Answers the address to go to with it. */
export async function declineRequest(query: string): Promise<string> {
	return answerOf(await post<unknown>(`${PATH}/decline`, { query }));
}

function answerOf(answer: unknown): string {
	const to = parseApiResponse(AnswerSchema, answer).redirect_to;
	if (!canOpen(to)) throw new Error("The answer can't be sent: its address isn't a safe one.");
	return to;
}

/**
 * Whether this page sends the browser there: https, or plain http to an app on
 * this computer. The API has checked the address against the assistant's own
 * already; this is so that no answer of its could run a script here or send a
 * code in the clear.
 */
export function canOpen(address: string): boolean {
	try {
		const { protocol } = new URL(address);
		return protocol === "https:" || (protocol === "http:" && isLoopbackUrl(address));
	} catch {
		return false;
	}
}
