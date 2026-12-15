/**
 * The assistants connected to the account (docs/mcp.md § The token), those with
 * a token and those that signed in: the one read the Settings list and the
 * notice of a new one (`widgets/new-access`) share, so that one revoked in the
 * list is gone from both.
 */
import { queryOptions } from "@tanstack/react-query";
import { ApiMcpTokenListSchema, get, parseApiResponse } from "@/shared/api";
import { sessionAccountId } from "@/shared/session";

export const ASSISTANTS_PATH = "/api/account/mcp-tokens";

/**
 * Kept apart by account: an answer that comes in after a sign-out must not tell
 * the next person in the tab of somebody else's.
 */
export const assistantsQuery = () =>
	queryOptions({
		queryKey: ["assistant-tokens", sessionAccountId()],
		queryFn: async () =>
			parseApiResponse(ApiMcpTokenListSchema, await get<unknown>(ASSISTANTS_PATH)),
	});
