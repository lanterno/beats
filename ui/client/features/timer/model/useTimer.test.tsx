/**
 * A timer started or stopped somewhere else — an assistant, the daemon, the
 * wall clock — reaches an open page through the polled status alone, so the
 * lists it changed are read again from there.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, expect, it, vi } from "vitest";

const { fetchTimerStatus } = vi.hoisted(() => ({ fetchTimerStatus: vi.fn() }));
vi.mock("../api", () => ({ fetchTimerStatus }));

import { projectKeys } from "@/entities/project";
import { sessionKeys } from "@/entities/session";
import { timerStatusKey, useTimer } from "./useTimer";

const IDLE = { isBeating: false, project: null, since: null };
const RUNNING = {
	isBeating: true,
	project: { id: "a", name: "Acme" },
	since: "2026-12-15T10:00:00Z",
};

beforeEach(() => localStorage.clear());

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
	expect(invalidate).toHaveBeenCalledWith({ queryKey: projectKeys.all });
	expect(invalidate).toHaveBeenCalledWith({ queryKey: sessionKeys.all });
});
