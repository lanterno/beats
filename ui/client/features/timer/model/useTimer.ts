/**
 * Timer State Management Hook
 * Manages timer state with API sync and localStorage persistence.
 */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { projectKeys } from "@/entities/project";
import { sessionKeys } from "@/entities/session";
import {
	apiMutate,
	assistantNotesRootKey,
	billingRootKey,
	organisationsRootKey,
} from "@/shared/api";
import { notifySyncWork, parseUtcIso } from "@/shared/lib";
import { fetchTimerStatus } from "../api";
import type { TimerState } from "./types";

const STORAGE_KEY = "project_hours_timer";
/**
 * The timer status query's key. Exported so a page can subscribe to the
 * running beat with the same key the timer keeps fresh (the project page's
 * "→ now" row) rather than a second query on a second interval.
 */
export const timerStatusKey = ["timer", "status"] as const;
const REFETCH_WHILE_RUNNING_MS = 15_000;
const REFETCH_WHILE_IDLE_MS = 30_000;

export function useTimer() {
	const queryClient = useQueryClient();

	const [timerState, setTimerState] = useState<TimerState>(() => {
		// Initialize with localStorage if available
		const stored = localStorage.getItem(STORAGE_KEY);
		if (stored) {
			try {
				return JSON.parse(stored);
			} catch {
				// Fall through to default
			}
		}
		return {
			isRunning: false,
			selectedProjectId: null,
			elapsedSeconds: 0,
			customStartTime: null,
		};
	});

	const apiStartTimeRef = useRef<string | null>(null);
	const isSyncingFromApiRef = useRef(false);
	// The polled status's `since`, once one has loaded: undefined before, null while idle.
	const seenSinceRef = useRef<string | null | undefined>(undefined);

	// Fetch timer status from API. Interval adapts to running state and pauses
	// on hidden tabs; TanStack Query also refetches on focus / reconnect, always,
	// having no stale time: the person may be coming back from where they just
	// started the timer.
	const { data: status } = useQuery({
		queryKey: timerStatusKey,
		queryFn: fetchTimerStatus,
		refetchInterval: (query) =>
			query.state.data?.isBeating ? REFETCH_WHILE_RUNNING_MS : REFETCH_WHILE_IDLE_MS,
		refetchIntervalInBackground: false,
		staleTime: 0,
		refetchOnWindowFocus: true,
		refetchOnReconnect: true,
	});

	// Sync local state from fetched status
	useEffect(() => {
		if (!status) return;

		// A timer started or stopped elsewhere — an assistant, the companion, the
		// daemon, the wall clock — leaves the same behind as one stopped here, and
		// moves the billing budgets' running timer: read them again. The first
		// status is not a change.
		const since = status.isBeating ? (status.since ?? null) : null;
		if (seenSinceRef.current !== undefined && seenSinceRef.current !== since) {
			queryClient.invalidateQueries({ queryKey: projectKeys.all });
			queryClient.invalidateQueries({ queryKey: sessionKeys.all });
			queryClient.invalidateQueries({ queryKey: billingRootKey });
			// A stop elsewhere finished an entry, which the organisation reads.
			queryClient.invalidateQueries({ queryKey: organisationsRootKey });
			// An assistant that ran the timer may have left a note with it.
			queryClient.invalidateQueries({ queryKey: assistantNotesRootKey });
		}
		seenSinceRef.current = since;

		if (status.isBeating && status.since && status.project?.id) {
			const startTime = parseUtcIso(status.since);
			const elapsedSeconds = Math.floor((Date.now() - startTime.getTime()) / 1000);

			isSyncingFromApiRef.current = true;
			apiStartTimeRef.current = status.since;

			setTimerState({
				isRunning: true,
				selectedProjectId: status.project.id,
				elapsedSeconds,
				customStartTime: status.since,
			});

			queueMicrotask(() => {
				isSyncingFromApiRef.current = false;
			});
		} else {
			isSyncingFromApiRef.current = true;
			apiStartTimeRef.current = null;

			setTimerState((prev) => {
				if (prev.isRunning) {
					return {
						...prev,
						isRunning: false,
						selectedProjectId: null,
						elapsedSeconds: 0,
						customStartTime: null,
					};
				}
				return prev;
			});

			queueMicrotask(() => {
				isSyncingFromApiRef.current = false;
			});
		}
	}, [status, queryClient]);

	// Update localStorage when timer state changes (but not from API sync)
	useEffect(() => {
		if (!isSyncingFromApiRef.current) {
			localStorage.setItem(STORAGE_KEY, JSON.stringify(timerState));
		}
	}, [timerState]);

	// Timer interval - update elapsed seconds if timer is running
	useEffect(() => {
		if (!timerState.isRunning) return;

		const interval = setInterval(() => {
			setTimerState((prev) => {
				if (prev.customStartTime && apiStartTimeRef.current === prev.customStartTime) {
					const startTime = parseUtcIso(prev.customStartTime);
					const now = new Date();
					const elapsedSeconds = Math.floor((now.getTime() - startTime.getTime()) / 1000);
					return { ...prev, elapsedSeconds };
				}
				return { ...prev, elapsedSeconds: prev.elapsedSeconds + 1 };
			});
		}, 1000);

		return () => clearInterval(interval);
	}, [timerState.isRunning]);

	const startTimer = useCallback(
		async (projectId: string, startTime?: string) => {
			const timerStartTime = startTime || new Date().toISOString();

			setTimerState({
				isRunning: true,
				selectedProjectId: projectId,
				elapsedSeconds: 0,
				customStartTime: timerStartTime,
			});
			apiStartTimeRef.current = timerStartTime;

			const result = await apiMutate<void>("POST", `/api/projects/${projectId}/start`, {
				time: timerStartTime,
			});
			if (result.status === "sent") {
				queryClient.invalidateQueries({ queryKey: timerStatusKey });
				// A billing budget answers a running timer with the instants it crosses at.
				queryClient.invalidateQueries({ queryKey: billingRootKey });
				queryClient.invalidateQueries({ queryKey: organisationsRootKey });
			} else {
				notifySyncWork();
			}
		},
		[queryClient],
	);

	const stopTimer = useCallback(
		async (customStopTime?: string) => {
			const currentState = timerState;
			if (!currentState.isRunning || !currentState.selectedProjectId) {
				return;
			}

			const stopTime = customStopTime || new Date().toISOString();

			setTimerState({
				isRunning: false,
				selectedProjectId: null,
				elapsedSeconds: 0,
				customStartTime: null,
			});
			apiStartTimeRef.current = null;

			const result = await apiMutate<void>("POST", "/api/projects/stop", { time: stopTime });
			if (result.status === "sent") {
				queryClient.invalidateQueries({ queryKey: timerStatusKey });
				queryClient.invalidateQueries({ queryKey: projectKeys.all });
				queryClient.invalidateQueries({ queryKey: sessionKeys.all });
				// A stopped timer is a finished entry: the month's billing counts it now.
				queryClient.invalidateQueries({ queryKey: billingRootKey });
				queryClient.invalidateQueries({ queryKey: organisationsRootKey });
			} else {
				notifySyncWork();
			}
		},
		[timerState, queryClient],
	);

	const selectProject = useCallback((projectId: string | null) => {
		setTimerState((prev) => ({ ...prev, selectedProjectId: projectId }));
	}, []);

	const setCustomStartTime = useCallback((startTime: string | null) => {
		setTimerState((prev) => ({ ...prev, customStartTime: startTime }));
	}, []);

	// The central sync engine (useSyncEngine in Layout) drains the queue on
	// reconnect; timer invalidation happens below when that drain completes.
	// We watch the server-side timer status query — it refetches on reconnect
	// via TanStack Query and restores the authoritative state.

	return {
		isRunning: timerState.isRunning,
		selectedProjectId: timerState.selectedProjectId,
		elapsedSeconds: timerState.elapsedSeconds,
		customStartTime: timerState.customStartTime,
		startTimer,
		stopTimer,
		selectProject,
		setCustomStartTime,
	};
}
