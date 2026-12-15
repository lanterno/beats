/**
 * The project page's notes from assistants: nothing while there are none, the
 * newest few with the rest a click away, the next page asked for only when the
 * ones read run out, and a note on a session opening that session's week.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AssistantNote, AssistantNotes } from "@/entities/assistant-note";
import type { ProjectWithDuration } from "@/entities/project";
import type { Session } from "@/entities/session";
import { AssistantNotesPanel } from "./AssistantNotesPanel";

const PROJECT: ProjectWithDuration = {
	id: "p1",
	name: "Acme",
	color: "#5B9CF6",
	archived: false,
	goalOverrides: [],
	autostartRepos: [],
	kind: "side_project",
	totalMinutes: 0,
	weeklyMinutes: 0,
};

const SESSION: Session = {
	id: "s1",
	projectId: "p1",
	startTime: new Date(2026, 11, 14, 9, 12).toISOString(),
	endTime: new Date(2026, 11, 14, 11, 40).toISOString(),
	duration: 148,
	tags: [],
};

const notes = (n: number, over: Partial<AssistantNote> = {}): AssistantNote[] =>
	Array.from({ length: n }, (_, i) => ({
		id: `n${i}`,
		assistant: "Claude Code",
		projectId: "p1",
		summary: `Note ${i}`,
		references: [],
		at: "2026-12-15T10:00:00Z",
		...over,
	}));

function renderPanel(read: Partial<AssistantNotes>) {
	const loadMore = vi.fn();
	const onOpenWeek = vi.fn();
	render(
		<QueryClientProvider client={new QueryClient()}>
			<AssistantNotesPanel
				project={PROJECT}
				notes={{ notes: [], hasMore: false, loadMore, loadingMore: false, ...read }}
				sessions={[SESSION]}
				onOpenWeek={onOpenWeek}
			/>
		</QueryClientProvider>,
	);
	return { loadMore, onOpenWeek };
}
const more = () => screen.getByRole("button", { name: "Show more" });

afterEach(cleanup);

describe("AssistantNotesPanel", () => {
	it("is not there while there are none", () => {
		renderPanel({});
		expect(screen.queryByRole("region")).toBeNull();
	});

	it("shows the newest few, then more, then fewer again", async () => {
		const { loadMore } = renderPanel({ notes: notes(6) });
		expect(screen.getAllByText(/^Note \d/)).toHaveLength(3);

		await userEvent.click(more());
		expect(screen.getAllByText(/^Note \d/)).toHaveLength(6);
		expect(loadMore).not.toHaveBeenCalled();

		await userEvent.click(screen.getByRole("button", { name: "Show fewer" }));
		expect(screen.getAllByText(/^Note \d/)).toHaveLength(3);
	});

	it("asks for the next page once the ones read run out", async () => {
		const { loadMore } = renderPanel({ notes: notes(20), hasMore: true });
		await userEvent.click(more());
		expect(loadMore).not.toHaveBeenCalled();
		await userEvent.click(more());
		expect(loadMore).toHaveBeenCalledTimes(1);
	});

	it("says which session a note is on, and opens its week", async () => {
		const { onOpenWeek } = renderPanel({ notes: notes(1, { sessionId: "s1" }) });
		await userEvent.click(screen.getByRole("button", { name: "Mon Dec 14, 09:12 → 11:40" }));
		expect(onOpenWeek).toHaveBeenCalledWith("2026-12-14");
	});
});
