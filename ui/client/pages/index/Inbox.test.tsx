import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Inbox } from "./Inbox";

const mutate = vi.fn();
const useInboxMock = vi.fn();
const waiting = vi.fn();
const offers = vi.fn();
const timer = { runningProjectId: null as string | null, play: vi.fn(), stop: vi.fn() };

vi.mock("@/entities/intelligence", () => ({
	useInbox: () => useInboxMock(),
	useDismissInboxItem: () => ({ mutate }),
}));

vi.mock("@/entities/session", () => ({
	useTimerOffers: (enabled: boolean) => ({ data: enabled ? offers() : undefined }),
}));
vi.mock("@/features/timer", () => ({ useTimerControls: () => timer }));

vi.mock("@/entities/assistant-request", async () => ({
	...(await vi.importActual<object>("@/entities/assistant-request")),
	useWaitingRequests: () => ({ data: waiting() }),
}));
vi.mock("@/entities/project", async () => ({
	...(await vi.importActual<object>("@/entities/project")),
	useProjects: () => ({ data: [{ id: "p1", name: "Alpha" }] }),
}));

function renderInbox() {
	return render(
		<MemoryRouter>
			<Inbox />
		</MemoryRouter>,
	);
}

describe("Inbox", () => {
	afterEach(cleanup);

	beforeEach(() => {
		mutate.mockReset();
		useInboxMock.mockReset();
		waiting.mockReset();
		offers.mockReset();
		timer.runningProjectId = null;
		timer.play.mockReset().mockResolvedValue(true);
		localStorage.clear();
	});

	describe("a timer the daemon offers", () => {
		beforeEach(() => {
			useInboxMock.mockReturnValue({ data: { items: [] }, isLoading: false });
			offers.mockReturnValue([
				{ id: "o1", project_id: "p1", project_name: "Alpha", suggested_at: "2026-12-24T10:00:00Z" },
			]);
		});

		it("starts in one press, and is then answered", async () => {
			renderInbox();
			await userEvent.click(screen.getByRole("button", { name: /Start the timer/ }));
			expect(timer.play).toHaveBeenCalledWith("p1");
			expect(screen.queryByText("Working on Alpha?")).toBeNull();
		});

		it("stays when the timer could not be started", async () => {
			timer.play.mockResolvedValue(false);
			renderInbox();
			await userEvent.click(screen.getByRole("button", { name: /Start the timer/ }));
			expect(screen.getByText("Working on Alpha?")).toBeInTheDocument();
		});

		it("stays dismissed after a reload, and the next offer shows", async () => {
			renderInbox();
			await userEvent.click(screen.getByRole("button", { name: /Dismiss the timer offer/ }));
			cleanup();
			expect(renderInbox().container).toBeEmptyDOMElement();
			cleanup();
			offers.mockReturnValue([
				{ id: "o2", project_id: "p1", project_name: "Alpha", suggested_at: "2026-12-24T12:00:00Z" },
			]);
			renderInbox();
			expect(screen.getByText("Working on Alpha?")).toBeInTheDocument();
		});

		it("is not made while a timer runs", () => {
			timer.runningProjectId = "p2";
			expect(renderInbox().container).toBeEmptyDOMElement();
		});
	});

	it("dismisses any inbox kind by its full server id", async () => {
		useInboxMock.mockReturnValue({
			data: {
				items: [
					{
						id: "suggestion:p1:2026-05-29",
						kind: "suggestion",
						severity: "low",
						title: "Plan 30 min on Alpha",
						body: "unmet goal",
					},
					{
						id: "project_health:p2",
						kind: "project_health",
						severity: "medium",
						title: "Beta needs attention",
						body: "stale",
					},
				],
			},
			isLoading: false,
		});

		renderInbox();
		expect(screen.getByText("Plan 30 min on Alpha")).toBeInTheDocument();

		// Dismissing a SUGGESTION must hit the server with its full prefixed id
		// (the old code only dismissed patterns server-side, leaking suggestions
		// to per-day localStorage).
		await userEvent.click(screen.getByRole("button", { name: "Dismiss Plan 30 min on Alpha" }));
		expect(mutate).toHaveBeenCalledWith("suggestion:p1:2026-05-29");

		// And a project_health item dismisses by its id too.
		await userEvent.click(screen.getByRole("button", { name: "Dismiss Beta needs attention" }));
		expect(mutate).toHaveBeenCalledWith("project_health:p2");
	});

	it("shows what an assistant waits for, with no way to dismiss it", () => {
		waiting.mockReturnValue([
			{
				id: "r1",
				assistant: "Claude Code",
				change: { kind: "days-off", projectIds: ["p1"], days: ["2026-12-21"], halfDay: false },
			},
		]);
		useInboxMock.mockReturnValue({ data: undefined, isLoading: true });

		renderInbox();
		expect(screen.getByText("Claude Code asks to mark a day off on Alpha")).toBeInTheDocument();
		expect(screen.getByRole("link", { name: /Approve or decline/ })).toHaveAttribute(
			"href",
			"/assistant-requests/r1",
		);
		expect(screen.queryByRole("button")).toBeNull();
	});

	it("renders nothing while loading", () => {
		useInboxMock.mockReturnValue({ data: undefined, isLoading: true });
		const { container } = renderInbox();
		expect(container).toBeEmptyDOMElement();
	});

	it("renders nothing when there are no items", () => {
		useInboxMock.mockReturnValue({ data: { items: [] }, isLoading: false });
		const { container } = renderInbox();
		expect(container).toBeEmptyDOMElement();
	});
});
