/**
 * Assistant request API functions, under /api/assistant-requests. There is no
 * create: an assistant asks through the MCP server.
 */
import {
	ApiAssistantRequestListSchema,
	ApiAssistantRequestSchema,
	ApiError,
	get,
	parseApiResponse,
	post,
} from "@/shared/api";
import { type AssistantRequest, toAssistantRequest } from "../model";

const PATH = "/api/assistant-requests";

/** `id` may be whatever stood in the page's address. */
const pathOf = (id: string) => `${PATH}/${encodeURIComponent(id)}`;

/** Those waiting for the person, newest first. An API older than requests has none. */
export async function fetchWaitingRequests(): Promise<AssistantRequest[]> {
	try {
		return parseApiResponse(ApiAssistantRequestListSchema, await get<unknown>(PATH)).map(
			toAssistantRequest,
		);
	} catch (error) {
		if (error instanceof ApiError && error.isNotFound()) return [];
		throw error;
	}
}

export async function fetchAssistantRequest(id: string): Promise<AssistantRequest> {
	return toAssistantRequest(
		parseApiResponse(ApiAssistantRequestSchema, await get<unknown>(pathOf(id))),
	);
}

export async function decideAssistantRequest(
	id: string,
	decision: "approve" | "decline",
): Promise<AssistantRequest> {
	return toAssistantRequest(
		parseApiResponse(ApiAssistantRequestSchema, await post<unknown>(`${pathOf(id)}/${decision}`)),
	);
}
