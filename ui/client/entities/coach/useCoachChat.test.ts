import { readFileSync } from "node:fs";
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ChatHistoryMessage } from "./api/coachApi";
import { chatFailure, MAX_QUESTION_LENGTH, useCoachChat } from "./useCoachChat";

const fetchChatHistoryMock = vi.fn();

vi.mock("./api/coachApi", () => ({
	fetchChatHistory: (...args: unknown[]) => fetchChatHistoryMock(...args),
}));

describe("useCoachChat history restore", () => {
	beforeEach(() => fetchChatHistoryMock.mockReset());
	afterEach(() => vi.clearAllMocks());

	it("restores only the most recent conversation and resumes its id", async () => {
		const history: ChatHistoryMessage[] = [
			// An older conversation that must NOT bleed into the restored thread.
			{
				role: "user",
				content: "old q",
				created_at: "2026-05-01T09:00:00Z",
				conversation_id: "conv-1",
			},
			{
				role: "assistant",
				content: "old a",
				created_at: "2026-05-01T09:00:01Z",
				conversation_id: "conv-1",
			},
			// The most recent conversation.
			{
				role: "user",
				content: "new q",
				created_at: "2026-05-28T09:00:00Z",
				conversation_id: "conv-2",
			},
			{
				role: "assistant",
				content: "new a",
				created_at: "2026-05-28T09:00:01Z",
				conversation_id: "conv-2",
			},
		];
		fetchChatHistoryMock.mockResolvedValue(history);

		const { result } = renderHook(() => useCoachChat());

		await waitFor(() => expect(result.current.loadingHistory).toBe(false));
		expect(result.current.messages.map((m) => m.content)).toEqual(["new q", "new a"]);
		expect(result.current.conversationId).toBe("conv-2");
	});

	it("does not put back a history that arrives after starting over", async () => {
		let arrive = (_history: ChatHistoryMessage[]) => {};
		fetchChatHistoryMock.mockReturnValue(
			new Promise<ChatHistoryMessage[]>((resolve) => {
				arrive = resolve;
			}),
		);
		const { result } = renderHook(() => useCoachChat());
		act(() => result.current.reset());
		await act(async () => arrive([{ role: "user", content: "old q", created_at: "2026-05-01" }]));

		expect(result.current.loadingHistory).toBe(false);
		expect(result.current.messages).toEqual([]);
	});

	it("starts empty when there is no history", async () => {
		fetchChatHistoryMock.mockResolvedValue([]);
		const { result } = renderHook(() => useCoachChat());

		await waitFor(() => expect(result.current.loadingHistory).toBe(false));
		expect(result.current.messages).toEqual([]);
		expect(result.current.conversationId).toBeNull();
	});
});

describe("useCoachChat sending", () => {
	beforeEach(() => fetchChatHistoryMock.mockResolvedValue([]));
	afterEach(() => {
		vi.restoreAllMocks();
		vi.unstubAllGlobals();
	});

	it("names the browser's timezone, so the coach's today is the user's", async () => {
		// Without it the route falls back to UTC, and the coach reads another
		// day's contract week than the project page shows.
		const resolved = Intl.DateTimeFormat().resolvedOptions();
		vi.spyOn(Intl.DateTimeFormat.prototype, "resolvedOptions").mockReturnValue({
			...resolved,
			timeZone: "Pacific/Auckland",
		});
		const fetchMock = vi.fn().mockResolvedValue(new Response("data: [DONE]\n\n"));
		vi.stubGlobal("fetch", fetchMock);

		const { result } = renderHook(() => useCoachChat());
		await waitFor(() => expect(result.current.loadingHistory).toBe(false));
		await result.current.sendMessage("hi");

		const url = new URL(String(fetchMock.mock.calls[0][0]), "http://localhost");
		expect(url.pathname).toBe("/api/coach/chat");
		expect(url.searchParams.get("tz")).toBe("Pacific/Auckland");
	});

	it("marks a refusal in the stream as the budget, with no gap above its sentence", async () => {
		// The status has gone once the stream began, so the budget arrives as an
		// error event carrying 429; nothing was written before it.
		const event = { type: "error", error: "This month's budget is used up.", code: 429 };
		vi.stubGlobal(
			"fetch",
			vi.fn().mockResolvedValue(new Response(`data: ${JSON.stringify(event)}\n\ndata: [DONE]\n\n`)),
		);

		const { result } = renderHook(() => useCoachChat());
		await waitFor(() => expect(result.current.loadingHistory).toBe(false));
		await result.current.sendMessage("hi");

		await waitFor(() => expect(result.current.messages).toHaveLength(2));
		expect(result.current.messages[1]).toMatchObject({
			role: "assistant",
			content: "This month's budget is used up.",
			failure: "budget",
		});
	});

	it("shows the envelope's sentence when the request itself is refused", async () => {
		const envelope = { detail: "Paused for everyone at the moment.", code: "COACH_PAUSED" };
		vi.stubGlobal(
			"fetch",
			vi.fn().mockResolvedValue(new Response(JSON.stringify(envelope), { status: 409 })),
		);

		const { result } = renderHook(() => useCoachChat());
		await waitFor(() => expect(result.current.loadingHistory).toBe(false));
		await result.current.sendMessage("hi");

		await waitFor(() => expect(result.current.messages).toHaveLength(2));
		expect(result.current.messages[1]).toMatchObject({
			content: "Paused for everyone at the moment.",
			failure: "unavailable",
		});
	});
});

it("takes a question as long as the API and the companion do", () => {
	const api = JSON.parse(readFileSync("client/shared/api/openapi.json", "utf8"));
	expect(MAX_QUESTION_LENGTH).toBe(api.components.schemas.ChatRequest.properties.message.maxLength);
	// Here, since the companion's own tests don't run for a change outside it.
	const app = readFileSync("../companion/lib/services/coach_story.dart", "utf8");
	expect(app).toContain(`const maxQuestionLength = ${MAX_QUESTION_LENGTH};`);
});

describe("chatFailure", () => {
	it("reads a 429 as the month's budget unless its code names the request limiter", () => {
		expect(chatFailure(429)).toBe("budget");
		expect(chatFailure(429, "BUDGET_EXCEEDED")).toBe("budget");
		expect(chatFailure(429, "RATE_LIMITED")).toBe("error");
	});

	it("reads not set up and paused as unavailable, anything else as an error", () => {
		expect(chatFailure(503, "COACH_NOT_CONFIGURED")).toBe("unavailable");
		expect(chatFailure(409, "COACH_PAUSED")).toBe("unavailable");
		expect(chatFailure(502)).toBe("error");
		expect(chatFailure(401, "UNAUTHORIZED")).toBe("error");
		expect(chatFailure(undefined)).toBe("error");
	});
});
