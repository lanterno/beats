/**
 * "Your timesheets" is the caller's own months. A decider's read answers
 * with everyone's, so theirs are picked out by `userId` — the membership's
 * own id. It used to match the address on the member row, which an account
 * that changed its email, or came in through single sign-on, no longer has:
 * the section then showed a decider "No months submitted yet." over their
 * own submitted months.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Timesheet } from "@/entities/organisation";
import type { ProjectWithDuration } from "@/entities/project";
import { MyTimesheetsSection } from "./MyTimesheetsSection";

const { state } = vi.hoisted(() => ({
	state: { sheets: [] as unknown[], projects: [] as unknown[], beats: [] as unknown[] },
}));

vi.mock("@/entities/organisation", async () => {
	const actual =
		await vi.importActual<typeof import("@/entities/organisation")>("@/entities/organisation");
	return {
		...actual,
		useTimesheets: () => ({ data: state.sheets, error: null }),
		useSubmitTimesheet: () => ({ isPending: false, mutate: vi.fn() }),
	};
});
vi.mock("@/entities/project", async () => {
	const actual = await vi.importActual<typeof import("@/entities/project")>("@/entities/project");
	return { ...actual, useProjects: () => ({ data: state.projects, error: null }) };
});
vi.mock("@/entities/session", async () => {
	const actual = await vi.importActual<typeof import("@/entities/session")>("@/entities/session");
	return { ...actual, useAllBeats: () => ({ data: state.beats }) };
});

function sheet(id: string, userId: string, month: string): Timesheet {
	return {
		id,
		projectId: "p1",
		projectName: "Backend",
		userId,
		month,
		status: "submitted",
		submittedAt: "2026-10-01T09:00:00Z",
		countedBy: [],
		countedWhole: false,
		countedDays: [],
		takesContract: true,
		history: [],
	};
}

afterEach(() => {
	cleanup();
	vi.useRealTimers();
	state.sheets = [];
	state.projects = [];
	state.beats = [];
});

/** What the month field offers once the project is chosen, on 27 December. */
function monthsOffered(): (string | null)[] {
	vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-27T10:00:00Z") });
	const project: Partial<ProjectWithDuration> = {
		id: "p1",
		name: "Backend",
		organisation: {
			id: "o1",
			name: "Acme",
			sharedFrom: "2026-12-27T09:00:00Z",
			contractManaged: false,
		},
	};
	state.projects = [project];
	render(
		<QueryClientProvider client={new QueryClient()}>
			<MyTimesheetsSection organisationId="o1" userId="u-me" timezone="Europe/Berlin" />
		</QueryClientProvider>,
	);
	fireEvent.change(screen.getByLabelText("Project"), { target: { value: "p1" } });
	return within(screen.getByLabelText("Month"))
		.getAllByRole("option")
		.map((option) => option.textContent);
}

describe("MyTimesheetsSection", () => {
	it("tells the member when the contract changed after a month was approved", () => {
		state.sheets = [
			{
				...sheet("s1", "u-me", "2026-09-01"),
				status: "approved",
				frozen: { worked: 42.5, expected: 160, balanceEnd: -12.3, entries: 20, absenceDays: 1 },
				supersededAt: "2026-10-20T10:00:00Z",
			},
		];
		render(
			<QueryClientProvider client={new QueryClient()}>
				<MyTimesheetsSection organisationId="o1" userId="u-me" timezone="Europe/Berlin" />
			</QueryClientProvider>,
		);

		expect(screen.getByText("Changed since")).toBeInTheDocument();
		expect(
			screen.getByText(/The contract, or the hours it counts, changed on Oct 20, 2026, after/),
		).toBeInTheDocument();
		// Still an approved month, frozen figures and all: nothing to resubmit.
		expect(screen.getByText(/42.5 h worked/)).toBeInTheDocument();
		expect(screen.queryByRole("button", { name: /^Resubmit/ })).not.toBeInTheDocument();
	});

	it("doesn't tell a member who has just joined that their months are in", () => {
		expect(monthsOffered()).toEqual(["No month to submit yet"]);
	});

	it("offers a month they worked before they were put on the project, until it is in", () => {
		state.beats = [
			{
				project_id: "p1",
				organisation_id: "o1",
				start: "2026-11-25T08:00:00Z",
				end: "2026-11-25T15:42:00Z",
			},
		];
		expect(monthsOffered()).toEqual(["November 2026"]);
		cleanup();
		state.sheets = [sheet("s1", "u-me", "2026-11-01")];
		expect(monthsOffered()).toEqual(["Every recent month is in"]);
	});

	it("shows the caller's own months out of everyone's", () => {
		state.sheets = [
			sheet("s1", "u-me", "2026-09-01"),
			sheet("s2", "u-other", "2026-08-01"),
			sheet("s3", "u-me", "2026-07-01"),
		];
		render(
			<QueryClientProvider client={new QueryClient()}>
				<MyTimesheetsSection organisationId="o1" userId="u-me" timezone="Europe/Berlin" />
			</QueryClientProvider>,
		);

		expect(screen.getByText("September 2026")).toBeInTheDocument();
		expect(screen.getByText("July 2026")).toBeInTheDocument();
		expect(screen.queryByText("August 2026")).not.toBeInTheDocument();
	});
});
