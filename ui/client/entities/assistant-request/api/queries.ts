/**
 * Assistant request TanStack Query hooks. An assistant asks from elsewhere, so
 * each read is made again on coming back to the tab.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, retryWhileUnreachable } from "@/shared/api";
import {
	decideAssistantRequest,
	fetchAssistantRequest,
	fetchWaitingRequests,
} from "./assistantRequestApi";

const assistantRequestKeys = {
	all: ["assistant-requests"] as const,
	waiting: () => [...assistantRequestKeys.all, "waiting"] as const,
	detail: (id: string) => [...assistantRequestKeys.all, "detail", id] as const,
};

/** What waits for the person's yes or no, newest first. */
export function useWaitingRequests() {
	return useQuery({
		queryKey: assistantRequestKeys.waiting(),
		queryFn: fetchWaitingRequests,
		staleTime: 0,
		refetchOnWindowFocus: true,
	});
}

export function useAssistantRequest(id: string) {
	return useQuery({
		queryKey: assistantRequestKeys.detail(id),
		queryFn: () => fetchAssistantRequest(id),
		staleTime: 0,
		refetchOnWindowFocus: true,
		retry: (failures, error) =>
			!(error instanceof ApiError && error.isNotFound()) && retryWhileUnreachable(failures, error),
	});
}

/**
 * Approve a request or decline it. Never sent twice by itself: an approval
 * whose answer was lost may have been written. Whatever came back, the request
 * is read again before this settles, so what is on screen is what became of
 * it. An approval may have written sessions, days off or a plan, which nearly
 * every figure in the app is made of, so every read is stale after one.
 */
export function useDecideRequest(id: string) {
	const queryClient = useQueryClient();
	return useMutation({
		mutationFn: (decision: "approve" | "decline") => decideAssistantRequest(id, decision),
		onSuccess: (request) => queryClient.setQueryData(assistantRequestKeys.detail(id), request),
		onSettled: async (_request, _error, decision) => {
			await queryClient.invalidateQueries({ queryKey: assistantRequestKeys.all });
			if (decision === "approve") queryClient.invalidateQueries();
		},
		retry: false,
	});
}
