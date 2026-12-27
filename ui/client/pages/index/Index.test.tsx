/**
 * Which home page an account gets: the first screen, one without figures, or the whole one.
 */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

const reads = vi.hoisted(() => ({ beats: {} as Record<string, unknown> }));
vi.mock("@/entities/project", async (actual) => ({
	...(await actual<typeof import("@/entities/project")>()),
	useProjects: () => ({ data: [] }),
}));
vi.mock("@/entities/session", () => ({ useAllBeats: () => reads.beats }));
vi.mock("./FirstRun", () => ({ FirstRun: () => <p>first screen</p> }));
vi.mock("./Inbox", () => ({ Inbox: () => <p>inbox</p> }));
vi.mock("./ProductivityScore", () => ({ ProductivityScore: () => <p>score</p> }));
vi.mock("./DailyBrief", () => ({ DailyBrief: () => <p>brief</p> }));
vi.mock("./WeekPanel", () => ({ WeekPanel: () => <p>week</p> }));
vi.mock("./TodayFeed", () => ({ TodayFeed: () => <p>feed</p> }));
vi.mock("./FlowHeadline", () => ({ FlowHeadline: () => null }));
vi.mock("@/features/quick-log", () => ({ QuickLog: () => null }));
vi.mock("./ProjectPulseList", () => ({ ProjectPulseList: () => null }));

import Index from "./Index";

const day = (n: number) => ({
	start: `2026-12-${10 + n}T09:00:00Z`,
	end: `2026-12-${10 + n}T10:00:00Z`,
});
const answer = (data: unknown[]) => ({ data, isError: false, isPaused: false, failureCount: 0 });

function shown(): string[] {
	const { container } = render(<Index />);
	return [...container.querySelectorAll("p")].map((p) => p.textContent ?? "");
}

afterEach(cleanup);

it("asks an account with no session, and still shows what waits for it", () => {
	reads.beats = answer([]);
	expect(shown()).toEqual(["inbox", "first screen"]);
});

it("holds the score, the brief and the week back until there are three days", () => {
	reads.beats = answer([day(1), day(2)]);
	expect(shown()).toEqual(["inbox", "feed"]);
	cleanup();
	reads.beats = answer([day(1), day(2), day(3)]);
	expect(shown()).toEqual(["score", "brief", "inbox", "week", "feed"]);
});

it("draws the whole page while the sessions cannot be reached, not a spinner", () => {
	reads.beats = {
		data: undefined,
		isError: false,
		isPaused: false,
		failureCount: 1,
		failureReason: new TypeError("Failed to fetch"),
		isLoading: true,
	};
	expect(shown()).toContain("score");
	expect(screen.queryByText(/Loading/)).not.toBeInTheDocument();
});

it("takes the focus that the first screen's button had", () => {
	reads.beats = answer([]);
	const { rerender } = render(<Index />);
	reads.beats = answer([{ start: "2026-12-11T09:00:00Z", end: null }]);
	rerender(<Index />);
	expect(screen.getByRole("heading", { level: 1 })).toHaveFocus();
});
