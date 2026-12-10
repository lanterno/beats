import { describe, expect, it } from "vitest";
import type { ChatMessage } from "@/entities/coach";
import { replyMood } from "./replyMood";

const reply = (failure?: ChatMessage["failure"]): ChatMessage => ({
	id: "a",
	role: "assistant",
	content: "…",
	failure,
});

describe("replyMood", () => {
	it("thinks while the reply streams and is happy once it is done", () => {
		expect(replyMood(reply(), true)).toBe("thinking");
		expect(replyMood(reply(), false)).toBe("happy");
	});

	it("sleeps when the budget is spent or he is paused or not set up", () => {
		expect(replyMood(reply("budget"), false)).toBe("sleepy");
		expect(replyMood(reply("unavailable"), false)).toBe("sleepy");
	});

	it("worries over a failed reply", () => {
		expect(replyMood(reply("error"), false)).toBe("worried");
	});

	it("shows the failure, not the work, when a refusal ends a reply mid-stream", () => {
		// The stream's error event and the end of streaming are one state update,
		// but a failure is never read as still thinking.
		expect(replyMood(reply("budget"), true)).toBe("sleepy");
		expect(replyMood(reply("error"), true)).toBe("worried");
	});
});
