/**
 * A timer started or stopped somewhere else — an assistant, the daemon, the
 * wall clock — reaches an open page through the polled status alone, so the
 * lists it changed are read again from there.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, expect, it, vi } from "vitest";

const { fetchTimerStatus, apiMutate } = vi.hoisted(() => ({
	fetchTimerStatus: vi.fn(),
	apiMutate: vi.fn(),
}));
vi.mock("../api", () => ({ fetchTimerStatus }));
vi.mock("@/shared/api", async (actual) => ({
	...(await actual<typeof import("@/shared/api")>()),
	apiMutate,
}));
// The queue it wakes lives in IndexedDB, which jsdom has not got.
vi.mock("@/shared/lib", async (actual) => ({
	...(await actual<typeof import("@/shared/lib")>()),
	notifySyncWork: vi.fn(),
}));

import { projectKeys } from "@/entities/project";
import { sessionKeys } from "@/entities/session";
import { ApiError } from "@/shared/api";
import { timerStatusKey, useTimer } from "./useTimer";

const IDLE = { isBeating: false, project: null, since: null };
const RUNNING = {
	isBeating: true,
	project: { id: "a", name: "Acme" },
	since: "2026-12-15T10:00:00Z",
};

beforeEach(() => {
	localStorage.clear();
	apiMutate.mockReset();
});

const clients: QueryClient[] = [];

async function open(status: typeof IDLE | typeof RUNNING) {
	fetchTimerStatus.mockResolvedValue(status);
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	clients.push(client);
	const { result } = renderHook(() => useTimer(), {
		wrapper: ({ children }: { children: ReactNode }) => (
			<QueryClientProvider client={client}>{children}</QueryClientProvider>
		),
	});
	await waitFor(() => expect(client.getQueryData(timerStatusKey)).toEqual(status));
	await waitFor(() => expect(result.current.isRunning).toBe(status.isBeating));
	return result;
}

it("keeps the project picked after a stop, so that Start goes on with it", async () => {
	const timer = await open(RUNNING);
	apiMutate.mockResolvedValue({ status: "sent" });
	fetchTimerStatus.mockResolvedValue(IDLE);
	await act(() => timer.current.stopTimer());
	expect(timer.current).toMatchObject({ isRunning: false, selectedProjectId: "a" });
});

it("switches in one write that says when, and starts when nothing runs", async () => {
	const timer = await open(RUNNING);
	const running = { project_id: "b", start: "2026-12-15T11:00:00Z" };
	apiMutate.mockResolvedValue({ status: "sent", data: { running, changed: true } });
	await act(async () => expect(await timer.current.playTimer("b")).toBe(true));
	expect(apiMutate.mock.calls).toEqual([
		["POST", "/api/projects/b/switch", { time: expect.any(String) }],
	]);

	const idle = await open(IDLE);
	apiMutate.mockClear();
	await act(() => idle.current.playTimer("b"));
	expect(apiMutate.mock.calls[0][1]).toBe("/api/projects/b/start");
});

it("shows what was there before when the server says no", async () => {
	const refusal = new ApiError(409, "This month is approved.");
	const running = await open(RUNNING);
	apiMutate.mockRejectedValue(refusal);
	// Not even what runs can be read again.
	fetchTimerStatus.mockRejectedValue(new TypeError("Failed to fetch"));
	await act(async () => expect(await running.current.playTimer("b")).toBe(false));
	expect(running.current).toMatchObject({ isRunning: true, selectedProjectId: "a" });

	// An idle status that stays idle would never have taken a refused start back.
	const idle = await open(IDLE);
	await act(() => idle.current.startTimer("b"));
	expect(idle.current.isRunning).toBe(false);
});

it("shows what the server says after a refused stop, not a clock nobody runs", async () => {
	const timer = await open(IDLE);
	// Waits for a connection, and is refused later out of sight of this page.
	apiMutate.mockResolvedValueOnce({ status: "queued" });
	await act(() => timer.current.startTimer("b"));
	expect(timer.current.isRunning).toBe(true);
	apiMutate.mockRejectedValue(new ApiError(400, "No timer is running."));
	await act(() => timer.current.stopTimer());
	expect(timer.current.isRunning).toBe(false);
});

it("sends a stop only after the start before it", async () => {
	const timer = await open(IDLE);
	let answer = (_: unknown) => {};
	apiMutate.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
	apiMutate.mockResolvedValue({ status: "sent" });
	let both: Promise<unknown> = Promise.resolve();
	await act(async () => {
		both = Promise.all([timer.current.playTimer("b"), timer.current.stopTimer()]);
	});
	expect(apiMutate).toHaveBeenCalledTimes(1);
	await act(async () => {
		answer({ status: "sent" });
		await both;
	});
	expect(apiMutate.mock.calls.map(([, path]) => path)).toEqual([
		"/api/projects/b/start",
		"/api/projects/stop",
	]);
	expect(timer.current.isRunning).toBe(false);
});

it("shows no status read while a write has no answer yet", async () => {
	const timer = await open(IDLE);
	let answer = (_: unknown) => {};
	apiMutate.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
	let start: Promise<unknown> = Promise.resolve();
	await act(async () => {
		start = timer.current.playTimer("b");
	});
	// The poll was on its way before the start was.
	fetchTimerStatus.mockResolvedValue(RUNNING);
	await act(async () => {
		await clients[clients.length - 1].refetchQueries({ queryKey: timerStatusKey });
		// A query tells its readers a tick after it has its answer.
		await new Promise((resolve) => setTimeout(resolve, 20));
	});
	expect(timer.current.selectedProjectId).toBe("b");

	const now = { ...RUNNING, project: { id: "b", name: "Beta" }, since: "2026-12-15T11:00:00Z" };
	fetchTimerStatus.mockResolvedValue(now);
	await act(async () => {
		answer({ status: "sent" });
		await start;
	});
	await waitFor(() => expect(timer.current.customStartTime).toBe(now.since));
});

it("leaves the running project alone when another is picked", async () => {
	const timer = await open(RUNNING);
	act(() => timer.current.selectProject("b"));
	expect(timer.current.selectedProjectId).toBe("a");
});

it("says so when only the stop of a switch could be made", async () => {
	const timer = await open(RUNNING);
	apiMutate.mockResolvedValue({ status: "sent", data: { running: null, changed: true } });
	fetchTimerStatus.mockResolvedValue(IDLE);
	await act(async () => expect(await timer.current.playTimer("b")).toBe(false));
	expect(timer.current.isRunning).toBe(false);
});

it("reads the lists again once a status shows a change made elsewhere, and not before", async () => {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	const invalidate = vi.spyOn(client, "invalidateQueries");
	const wrapper = ({ children }: { children: ReactNode }) => (
		<QueryClientProvider client={client}>{children}</QueryClientProvider>
	);

	fetchTimerStatus.mockResolvedValue(RUNNING);
	const { result } = renderHook(() => useTimer(), { wrapper });
	await waitFor(() => expect(result.current.selectedProjectId).toBe("a"));
	expect(invalidate).not.toHaveBeenCalled();

	fetchTimerStatus.mockResolvedValue(IDLE);
	await act(() => client.refetchQueries({ queryKey: timerStatusKey }));
	await waitFor(() => expect(result.current.isRunning).toBe(false));
	expect(result.current.selectedProjectId).toBe("a");
	expect(invalidate).toHaveBeenCalledWith({ queryKey: projectKeys.all });
	expect(invalidate).toHaveBeenCalledWith({ queryKey: sessionKeys.all });
});

it("remembers a pause over a reload, until the timer runs or another project is picked", async () => {
	const timer = await open(RUNNING);
	apiMutate.mockResolvedValue({ status: "sent" });
	fetchTimerStatus.mockResolvedValue(IDLE);
	await act(() => timer.current.pauseTimer());
	expect(apiMutate.mock.calls[0].slice(0, 2)).toEqual(["POST", "/api/projects/stop"]);
	const at = apiMutate.mock.calls[0][2].time;
	expect(timer.current).toMatchObject({ isRunning: false, selectedProjectId: "a", pausedAt: at });

	const again = await open(IDLE);
	expect(again.current.pausedAt).toBe(at);
	act(() => again.current.selectProject("a"));
	expect(again.current.pausedAt).toBe(at);
	act(() => again.current.selectProject("b"));
	expect(again.current.pausedAt).toBeNull();

	await act(() => timer.current.startTimer("a"));
	expect(timer.current.pausedAt).toBeNull();
	fetchTimerStatus.mockResolvedValue(IDLE);
	await act(() => timer.current.stopTimer());
	expect(timer.current.pausedAt).toBeNull();
});
