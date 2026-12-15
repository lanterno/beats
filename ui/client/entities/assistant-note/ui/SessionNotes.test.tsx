/**
 * An assistant's note is drawn as text whatever it holds, since something the
 * assistant read may have told it what to write, and is deleted only after
 * the person is asked.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { del } = vi.hoisted(() => ({ del: vi.fn() }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, del };
});

import type { AssistantNote } from "../model";
import { SessionNotes } from "./SessionNotes";

const NOTE: AssistantNote = {
	id: "n1",
	assistant: "Claude Code",
	projectId: "p1",
	sessionId: "s1",
	summary: "<b>Done</b> with [the export](https://evil.example/a)",
	status: "in_progress",
	nextStep: "Open https://evil.example/b",
	references: ["https://evil.example/c", "javascript:alert(1)", "src/export.ts"],
	at: "2026-12-15T10:00:00Z",
};

function renderNotes(notes: AssistantNote[]) {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<SessionNotes notes={notes} />
		</QueryClientProvider>,
	);
}
const openFirst = () => userEvent.click(screen.getAllByRole("button", { name: /Claude Code/ })[0]);

beforeEach(() => {
	vi.clearAllMocks();
});
afterEach(cleanup);

describe("SessionNotes", () => {
	it("draws markup, markdown and references as the text they are", async () => {
		renderNotes([NOTE]);
		await openFirst();

		expect(screen.getByText(NOTE.summary)).toBeTruthy();
		const references = within(screen.getByRole("list", { name: "References" }));
		expect(references.getAllByRole("listitem").map((li) => li.textContent)).toEqual(
			NOTE.references,
		);
		expect(screen.getByText("In progress")).toBeTruthy();
		expect(document.querySelector("a, b, [href]")).toBeNull();
	});

	it("deletes a note only once the person has said so", async () => {
		del.mockResolvedValue(undefined);
		renderNotes([NOTE]);
		await openFirst();
		const bin = screen.getByRole("button", { name: "Delete the note from Claude Code" });

		await userEvent.click(bin);
		await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
		expect(del).not.toHaveBeenCalled();

		await userEvent.click(bin);
		await userEvent.click(screen.getByRole("button", { name: "Delete" }));
		await waitFor(() => expect(del).toHaveBeenCalledWith("/api/assistant-notes/n1"));
	});

	it("keeps a long run of notes behind a button", async () => {
		renderNotes(["1", "2", "3", "4", "5"].map((id) => ({ ...NOTE, id })));
		expect(screen.getAllByRole("listitem")).toHaveLength(3);

		await userEvent.click(screen.getByRole("button", { name: "2 more from assistants" }));
		expect(screen.getAllByRole("listitem")).toHaveLength(5);
	});
});
