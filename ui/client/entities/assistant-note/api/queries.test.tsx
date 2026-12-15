/**
 * The notes on the sessions a page shows are one bounded read, whatever week
 * they are of; an API older than notes has none; and a note gone already
 * counts as deleted.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { get, del } = vi.hoisted(() => ({ get: vi.fn(), del: vi.fn() }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, del };
});

import { ApiError } from "@/shared/api";
import { useDeleteAssistantNote, useProjectNotes, useSessionNotes } from "./queries";

/** A note left at local noon of a December day. */
const note = (day: number, beatId: string) => ({
	id: `n${day}`,
	assistant: "Claude Code",
	project_id: "p1",
	beat_id: beatId,
	summary: "Did it",
	status: null,
	next_step: null,
	references: [],
	at: new Date(2026, 11, day, 12).toISOString(),
});

function render<T>(hook: () => T) {
	const client = new QueryClient({
		defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
	});
	const wrapper = ({ children }: { children: ReactNode }) => (
		<QueryClientProvider client={client}>{children}</QueryClientProvider>
	);
	return renderHook(hook, { wrapper });
}
const settle = () => act(() => new Promise((resolve) => setTimeout(resolve, 20)));

beforeEach(() => {
	vi.clearAllMocks();
});

describe("useProjectNotes", () => {
	it("has none on an API older than notes, and asks once", async () => {
		get.mockRejectedValue(new ApiError(404, "Not Found"));
		const { result } = render(() => useProjectNotes("p1"));
		await settle();

		expect(result.current).toMatchObject({ notes: [], hasMore: false });
		expect(get).toHaveBeenCalledTimes(1);
	});
});

describe("useSessionNotes", () => {
	const asked = () => get.mock.calls.map(([path]) => new URL(path, "http://x").searchParams);

	it("asks for the shown sessions at once, and for no page but theirs", async () => {
		get
			.mockResolvedValueOnce({ notes: [note(15, "s1"), note(14, "s2")], next_before: "1.a" })
			.mockResolvedValueOnce({ notes: [note(13, "s1")], next_before: null });
		const { result } = render(() => useSessionNotes(["s2", "s1", "s1"]));
		await waitFor(() => expect(result.current.size).toBe(2));

		expect(result.current.get("s1")?.map((n) => n.id)).toEqual(["n15", "n13"]);
		expect(asked().map((q) => [q.getAll("beat_id"), q.get("before")])).toEqual([
			[["s1", "s2"], null],
			[["s1", "s2"], "1.a"],
		]);
	});

	it("asks for no more sessions at once than the API takes", async () => {
		get.mockResolvedValue({ notes: [], next_before: null });
		render(() => useSessionNotes(Array.from({ length: 101 }, (_, i) => `s${i}`)));
		await waitFor(() => expect(get).toHaveBeenCalledTimes(2));

		expect(asked().map((q) => q.getAll("beat_id").length)).toEqual([100, 1]);
	});

	it("asks nothing while no session is shown", async () => {
		render(() => useSessionNotes([]));
		await settle();
		expect(get).not.toHaveBeenCalled();
	});
});

describe("useDeleteAssistantNote", () => {
	it("takes a note that is gone already for deleted", async () => {
		del.mockRejectedValue(new ApiError(404, "Note not found"));
		const { result } = render(() => useDeleteAssistantNote());

		await act(async () => {
			await expect(result.current.mutateAsync("n1")).resolves.toBeUndefined();
		});
	});
});
