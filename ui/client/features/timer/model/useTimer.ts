/**
 * Timer State Management Hook
 * Manages timer state with API sync and localStorage persistence.
 */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { projectKeys } from "@/entities/project";
import { sessionKeys } from "@/entities/session";
import {
	type ApiBeat,
	ApiError,
	apiMutate,
	assistantNotesRootKey,
	billingRootKey,
	describeError,
	organisationsRootKey,
} from "@/shared/api";
import { notifySyncWork, onReplayed, parseUtcIso, timerWriteWaits } from "@/shared/lib";
import { fetchTimerStatus } from "../api";
import type { TimerState, TimerSwitch } from "./types";

const STORAGE_KEY = "project_hours_timer";
/**
 * The timer status query's key. Exported so a page can subscribe to the
 * running beat with the same key the timer keeps fresh (the project page's
 * "→ now" row) rather than a second query on a second interval.
 */
export const timerStatusKey = ["timer", "status"] as const;
const NOTHING_RUNS = { isBeating: false, project: null, since: null };
const REFETCH_WHILE_RUNNING_MS = 15_000;
const REFETCH_WHILE_IDLE_MS = 30_000;
const TIMER_CHANGED = "The timer had changed on another device, so your stop was not applied.";
const SIGNED_OUT = "You were signed out. Sign in again and your stop is saved.";

function refusalText(err: unknown, fallback: string): string {
	return err instanceof ApiError && err.code === "TIMER_CHANGED"
		? TIMER_CHANGED
		: describeError(err, fallback);
}

/**
 * How a write ended: `queued` waits for a connection, or `signedOut` for the person to sign
 * in again, which has been said in a toast, as has why one was `refused`.
 */
type Change<T> =
	| { status: "sent"; data?: T; latest: boolean }
	| { status: "queued"; signedOut: boolean }
	| { status: "refused" };

const runningOn = (projectId: string, since: string): TimerState => ({
	isRunning: true,
	selectedProjectId: projectId,
	elapsedSeconds: 0,
	customStartTime: since,
});

/** Stopped, with the project still picked: the next start is most often on it again. */
const stoppedOn = (projectId: string | null, pausedAt: string | null = null): TimerState => ({
	isRunning: false,
	selectedProjectId: projectId,
	elapsedSeconds: 0,
	customStartTime: null,
	pausedAt,
});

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
	// Writes without an answer yet: until they have one, a status read is older than the page.
	const pendingRef = useRef(0);
	const allAnswered = useCallback(() => pendingRef.current === 0 && !timerWriteWaits(), []);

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

	const show = useCallback(
		(status: Awaited<ReturnType<typeof fetchTimerStatus>>) => {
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

				setTimerState((prev) => (prev.isRunning ? stoppedOn(prev.selectedProjectId) : prev));

				queueMicrotask(() => {
					isSyncingFromApiRef.current = false;
				});
			}
		},
		[queryClient],
	);

	// Sync local state from fetched status
	useEffect(() => {
		if (status && allAnswered()) show(status);
	}, [status, show, allAnswered]);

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

	// What a click acts on: the callbacks below read the state here, so they stay the
	// same functions while the clock ticks.
	const latestRef = useRef(timerState);
	useEffect(() => {
		latestRef.current = timerState;
	}, [timerState]);

	// Writes go one after another: a stop that overtook the start before it would be
	// refused, and the start then land.
	const queueRef = useRef<Promise<unknown>>(Promise.resolve());
	const changesRef = useRef(0);

	/**
	 * Reads what runs and shows it, once every write has its answer: the last one reads for
	 * all. By hand, since a polled status that has not changed sets nothing.
	 */
	const showWhatRuns = useCallback(async () => {
		if (pendingRef.current > 0) return;
		await queryClient.cancelQueries({ queryKey: timerStatusKey });
		const now = await queryClient
			.fetchQuery({ queryKey: timerStatusKey, queryFn: fetchTimerStatus, staleTime: 0 })
			.catch(() => null);
		if (now && allAnswered()) show(now);
	}, [queryClient, show, allAnswered]);

	/**
	 * Shows `next` at once and sends the write. After a refusal it shows what the server
	 * says runs; what was shown before stands in until then.
	 */
	const change = useCallback(
		async <T>(
			next: TimerState,
			path: string,
			body: unknown,
			refusal: string,
		): Promise<Change<T>> => {
			const before = latestRef.current;
			const startedBefore = apiStartTimeRef.current;
			changesRef.current += 1;
			const mine = changesRef.current;
			latestRef.current = next;
			apiStartTimeRef.current = next.customStartTime;
			setTimerState(next);
			try {
				// Handed over at once, not once the one before was answered: whose it is has to
				// be read before this draws, which lets go of a session that has ended.
				const sending = apiMutate<T>("POST", path, body, { after: queueRef.current });
				queueRef.current = sending.catch(() => {});
				pendingRef.current += 1;
				const result = await sending.finally(() => {
					pendingRef.current -= 1;
				});
				if (result.status === "sent") {
					return { status: "sent", data: result.data, latest: changesRef.current === mine };
				}
				if (result.signedOut) toast.error(SIGNED_OUT);
				notifySyncWork();
				return { status: "queued", signedOut: result.signedOut === true };
			} catch (err) {
				toast.error(refusalText(err, refusal));
				// A later change is on the page by now, and answers for itself.
				if (changesRef.current !== mine) return { status: "refused" };
				latestRef.current = before;
				apiStartTimeRef.current = startedBefore;
				setTimerState(before);
				await showWhatRuns();
				return { status: "refused" };
			}
		},
		[showWhatRuns],
	);

	const refreshAfterStart = useCallback(() => {
		showWhatRuns();
		// A billing budget answers a running timer with the instants it crosses at.
		queryClient.invalidateQueries({ queryKey: billingRootKey });
		queryClient.invalidateQueries({ queryKey: organisationsRootKey });
	}, [queryClient, showWhatRuns]);

	const refreshAfterStop = useCallback(() => {
		// A stopped timer is a finished entry: the month's billing counts it now.
		refreshAfterStart();
		queryClient.invalidateQueries({ queryKey: projectKeys.all });
		queryClient.invalidateQueries({ queryKey: sessionKeys.all });
	}, [queryClient, refreshAfterStart]);

	/**
	 * A stop that waits ends the session in this page's list at once: the figures count one
	 * without an end up to now, and the list cannot be read again before the stop was sent.
	 */
	const endInList = useCallback(
		(time: string) => {
			queryClient.setQueryData<ApiBeat[]>(sessionKeys.allBeats(), (beats) =>
				beats?.map((beat) => (beat.end ? beat : { ...beat, end: time })),
			);
		},
		[queryClient],
	);

	// The queue was sent: a status read before that showed a timer the queue has since stopped.
	useEffect(
		() =>
			onReplayed(({ refused }) => {
				if (refused) toast.error(refusalText(refused, "The timer could not be changed."));
				refreshAfterStop();
			}),
		[refreshAfterStop],
	);

	const startTimer = useCallback(
		async (projectId: string, startTime?: string) => {
			const time = startTime || new Date().toISOString();
			const sent = await change<void>(
				runningOn(projectId, time),
				`/api/projects/${projectId}/start`,
				{ time },
				"The timer could not be started.",
			);
			if (sent.status !== "sent") return false;
			refreshAfterStart();
			return true;
		},
		[change, refreshAfterStart],
	);

	const stop = useCallback(
		async (time: string, paused: boolean): Promise<boolean> => {
			const { isRunning, selectedProjectId, customStartTime } = latestRef.current;
			if (!isRunning || !selectedProjectId) return false;
			// The timer it is meant for: another device may have started another since,
			// all the more once this has waited for a connection.
			const expected = customStartTime
				? { project_id: selectedProjectId, start: customStartTime }
				: undefined;
			const stopped = await change<void>(
				stoppedOn(selectedProjectId, paused ? time : null),
				"/api/projects/stop",
				{ time, expected },
				"The timer could not be stopped.",
			);
			if (stopped.status === "sent") refreshAfterStop();
			if (stopped.status === "queued") {
				endInList(time);
				// The next page to open, after signing in, draws the last status read at once.
				if (stopped.signedOut) queryClient.setQueryData(timerStatusKey, NOTHING_RUNS);
			}
			return stopped.status === "sent" || (stopped.status === "queued" && !stopped.signedOut);
		},
		[change, refreshAfterStop, endInList, queryClient],
	);

	/**
	 * Whether the stop stands, sent or waiting for a connection: false once it was refused,
	 * or waits for the person to sign in again. Either has been said.
	 */
	const stopTimer = useCallback(
		(customStopTime?: string) => stop(customStopTime || new Date().toISOString(), false),
		[stop],
	);
	/** Stops, and remembers here that it was to go on. */
	const pauseTimer = useCallback(() => stop(new Date().toISOString(), true), [stop]);

	/** Runs the timer on a project, whatever it runs on now: a start, or a switch in one write. */
	const playTimer = useCallback(
		async (projectId: string) => {
			const { isRunning, selectedProjectId } = latestRef.current;
			if (!isRunning) return startTimer(projectId);
			if (selectedProjectId === projectId) return true;
			const time = new Date().toISOString();
			const sent = await change<TimerSwitch>(
				runningOn(projectId, time),
				`/api/projects/${projectId}/switch`,
				{ time },
				"The timer could not be switched.",
			);
			if (sent.status === "queued") endInList(time);
			if (sent.status !== "sent") return false;
			const started = !sent.data || sent.data.running !== null;
			if (!started) {
				toast.error("The timer was stopped, but could not be started on the other project.");
				if (sent.latest) {
					latestRef.current = stoppedOn(projectId);
					apiStartTimeRef.current = null;
					setTimerState(latestRef.current);
				}
			}
			refreshAfterStop();
			return started;
		},
		[change, refreshAfterStop, startTimer, endInList],
	);

	const selectProject = useCallback((projectId: string | null) => {
		// Picked for the next start. While the timer runs, it says what runs.
		setTimerState((prev) =>
			prev.isRunning
				? prev
				: {
						...prev,
						selectedProjectId: projectId,
						pausedAt: projectId === prev.selectedProjectId ? prev.pausedAt : null,
					},
		);
	}, []);

	const setCustomStartTime = useCallback((startTime: string | null) => {
		setTimerState((prev) => ({ ...prev, customStartTime: startTime }));
	}, []);

	return {
		isRunning: timerState.isRunning,
		selectedProjectId: timerState.selectedProjectId,
		elapsedSeconds: timerState.elapsedSeconds,
		customStartTime: timerState.customStartTime,
		startTimer,
		pausedAt: timerState.pausedAt ?? null,
		stopTimer,
		pauseTimer,
		playTimer,
		selectProject,
		setCustomStartTime,
	};
}
