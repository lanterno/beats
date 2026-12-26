import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
	connectGoogleHealth,
	disconnectGoogleHealth,
	fetchBodyDays,
	fetchGoogleHealthStatus,
	setAssistantReads,
} from "./googleHealthApi";

const rootKey = ["google-health"] as const;

/** An API older than Google Health answers 404, which is not offered. */
export function useGoogleHealthStatus() {
	return useQuery({
		queryKey: [...rootKey, "status"],
		queryFn: fetchGoogleHealthStatus,
		staleTime: 60_000,
	});
}

/** The API reads Google again as it answers, at most every half hour. */
export function useBodyDays(start: string, end: string) {
	return useQuery({
		queryKey: [...rootKey, "days", start, end],
		queryFn: () => fetchBodyDays(start, end),
		staleTime: 10 * 60_000,
	});
}

function useHealthWrite<Input, Result>(write: (input: Input) => Promise<Result>) {
	const queryClient = useQueryClient();
	return useMutation({
		mutationFn: write,
		// Google's code works once: sent again, it would hide why it was refused.
		retry: false,
		onSettled: () => queryClient.invalidateQueries({ queryKey: rootKey }),
	});
}

export const useConnectGoogleHealth = () => useHealthWrite(connectGoogleHealth);
export const useSetAssistantReads = () => useHealthWrite(setAssistantReads);
export const useDisconnectGoogleHealth = () => useHealthWrite(disconnectGoogleHealth);
