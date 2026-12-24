/**
 * The page once all of the assistant's data is deleted: the conversation on it
 * is part of that data, and stayed beside the message that it was gone. And a
 * question longer than the API takes: it is not sent, and not cut either.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { get, del } = vi.hoisted(() => ({ get: vi.fn(), del: vi.fn() }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, del };
});

import { MAX_QUESTION_LENGTH } from "@/entities/coach";
import { ApiError } from "@/shared/api";
import Coach from "./Coach";

const REPLY = "You worked late on Tuesday.";

async function open() {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<Coach />
		</QueryClientProvider>,
	);
	await screen.findByText(REPLY);
}

async function deleteEverything() {
	await userEvent.click(screen.getByTitle(/memory$/));
	await userEvent.click(screen.getByRole("button", { name: /Delete all of .+data/ }));
	await userEvent.click(screen.getByRole("button", { name: "Delete everything" }));
	expect(del).toHaveBeenCalledWith("/api/coach/data");
}

describe("Coach", () => {
	beforeEach(() => {
		// jsdom has no scrollIntoView, which the page calls on every message.
		Element.prototype.scrollIntoView = vi.fn();
		get.mockImplementation(async (path: string) => {
			if (path.startsWith("/api/coach/status")) return { configured: true };
			if (path.startsWith("/api/coach/memory")) return { content: null, updated_at: null };
			const row = { created_at: "2026-12-22T09:00:00Z", conversation_id: "c1" };
			return [
				{ ...row, role: "user", content: "How was my week?" },
				{ ...row, role: "assistant", content: REPLY },
			];
		});
	});
	afterEach(() => {
		cleanup();
		vi.clearAllMocks();
		vi.unstubAllGlobals();
	});

	it("keeps a question that is too long, and says by how much", async () => {
		const send = vi.fn().mockResolvedValue(new Response("data: [DONE]\n\n"));
		vi.stubGlobal("fetch", send);
		await open();
		const box = screen.getByRole<HTMLTextAreaElement>("textbox");
		const ask = async (text: string) => {
			await userEvent.clear(box);
			await userEvent.click(box);
			await userEvent.paste(text);
			await userEvent.keyboard("{Enter}");
		};
		const most = `At most ${MAX_QUESTION_LENGTH.toLocaleString("en-US")} characters.`;
		await ask("a".repeat(MAX_QUESTION_LENGTH + 1_234));
		expect(box.value).toHaveLength(MAX_QUESTION_LENGTH + 1_234);
		expect(box).toHaveAccessibleDescription(`${most} This is 1,234 too many.`);
		// The count is not in what is announced: it changes with every key.
		expect(screen.getByRole("alert").textContent).toBe(most);
		expect(screen.getByTitle("Send")).toBeDisabled();
		expect(send).not.toHaveBeenCalled();

		await ask("🙂".repeat(MAX_QUESTION_LENGTH));
		expect(send).toHaveBeenCalledTimes(1);
		expect(box).toHaveValue("");
		expect(box).not.toHaveAccessibleDescription(/too many/);
		await waitFor(() => expect(screen.getByTitle("Send")).toBeInTheDocument());
	});

	it.each([
		["as most browsers mark it", { isComposing: true }],
		["as Safari does", { keyCode: 229 }],
	])("sends nothing on the Enter that takes a word from an input method, %s", async (_, key) => {
		const send = vi.fn().mockResolvedValue(new Response("data: [DONE]\n\n"));
		vi.stubGlobal("fetch", send);
		await open();
		const box = screen.getByRole<HTMLTextAreaElement>("textbox");
		await userEvent.type(box, "先週のじかん");
		fireEvent.keyDown(box, { key: "Enter", ...key });
		expect(send).not.toHaveBeenCalled();
		expect(box).toHaveValue("先週のじかん");
		fireEvent.keyDown(box, { key: "Enter" });
		expect(send).toHaveBeenCalledTimes(1);
		await waitFor(() => expect(screen.getByTitle("Send")).toBeInTheDocument());
	});

	it("says that he is an AI and can be wrong, in the middle of a conversation too", async () => {
		await open();
		expect(screen.getByText(REPLY)).toBeInTheDocument();
		expect(screen.getByRole("textbox")).toHaveAccessibleDescription(/is an AI and can be wrong/);
	});

	it("empties the conversation with the data", async () => {
		del.mockResolvedValue({ status: "ok" });
		await open();
		await deleteEverything();
		await waitFor(() => expect(screen.queryByText(REPLY)).not.toBeInTheDocument());
		expect(screen.queryByText("How was my week?")).not.toBeInTheDocument();
		expect(screen.getByText(/Ask me anything about your work/)).toBeInTheDocument();
	});

	it("lets go of a reply still being written", async () => {
		let write = (_text: string) => {};
		vi.stubGlobal("fetch", async (_url: string, { signal }: RequestInit) => {
			const body = new ReadableStream<Uint8Array>({
				start(stream) {
					signal?.addEventListener("abort", () => stream.error(signal.reason));
					write = (text) => {
						if (signal?.aborted) return;
						const event = `data: ${JSON.stringify({ type: "text", text })}\n\n`;
						stream.enqueue(new TextEncoder().encode(event));
					};
				},
			});
			return new Response(body);
		});
		del.mockResolvedValue({ status: "ok" });
		await open();
		await userEvent.type(screen.getByRole("textbox"), "And this week?{Enter}");
		act(() => write("So far"));
		await screen.findByText("So far");
		await deleteEverything();
		await screen.findByText(/Ask me anything about your work/);
		await act(async () => {
			write(" you are ahead.");
			await new Promise((resolve) => setTimeout(resolve, 20));
		});
		expect(screen.queryByText(/So far/)).not.toBeInTheDocument();
	});

	it("leaves it when nothing was deleted", async () => {
		del.mockRejectedValue(new ApiError(500, "Something went wrong."));
		await open();
		await deleteEverything();
		await waitFor(() =>
			expect(screen.getByRole("button", { name: "Delete everything" })).toBeEnabled(),
		);
		expect(screen.getByText(REPLY)).toBeInTheDocument();
	});
});
