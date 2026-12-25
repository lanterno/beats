import { queryOptions } from "@tanstack/react-query";
import {
	ApiError,
	type ApiKey,
	type ApiKeyCreated,
	ApiKeyCreatedSchema,
	ApiKeyListSchema,
	del,
	get,
	parseApiResponse,
	post,
	type Schemas,
} from "@/shared/api";
import { sessionAccountId } from "@/shared/session";

const API_KEYS_PATH = "/api/account/api-keys";

/**
 * Null from an API older than keys, which has none to make either: the two ship
 * apart. Kept apart by account, as the assistants are.
 */
export const apiKeysQuery = () =>
	queryOptions({
		queryKey: ["api-keys", sessionAccountId()],
		queryFn: async (): Promise<ApiKey[] | null> => {
			try {
				return parseApiResponse(ApiKeyListSchema, await get<unknown>(API_KEYS_PATH));
			} catch (error) {
				if (error instanceof ApiError && error.isNotFound()) return null;
				throw error;
			}
		},
	});

export async function makeApiKey(body: Schemas["ApiKeyCreate"]): Promise<ApiKeyCreated> {
	return parseApiResponse(ApiKeyCreatedSchema, await post<unknown>(API_KEYS_PATH, body));
}

export async function revokeApiKey(id: string): Promise<void> {
	await del(`${API_KEYS_PATH}/${id}`);
}
