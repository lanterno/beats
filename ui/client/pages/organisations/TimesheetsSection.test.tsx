/**
 * An approved sheet shows what approval froze and the way to reopen it;
 * a submitted one waits on Approve or Ask for changes. A viewer reads the
 * same list with no buttons. The names come off the row — a manager and a
 * viewer are shown this list and may not read the organisation's projects.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Timesheet } from "@/entities/organisation";
import { TimesheetsSection } from "./TimesheetsSection";

const { state, idle } = vi.hoisted(() => ({
	state: { sheets: [] as unknown[], figures: {} as { data?: unknown; error?: unknown } },
	idle: () => ({ isPending: false, mutate: vi.fn(), mutateAsync: vi.fn() }),
}));

vi.mock("@/entities/organisation", async () => {
	const actual =
		await vi.importActual<typeof import("@/entities/organisation")>("@/entities/organisation");
	return {
		...actual,
		useTimesheets: () => ({ data: state.sheets, error: null }),
		useTimesheetFigures: () => ({ data: undefined, error: null, ...state.figures }),
		// Neither list is read any more: this section's readers may not have them.
		useMembers: () => {
			throw new Error("the members are not read here");
		},
		useOrgProjects: () => {
			throw new Error("the projects are not read here");
		},
		useDecideTimesheet: idle,
		useReopenTimesheet: idle,
	};
});

function sheet(overrides: Partial<Timesheet>): Timesheet {
	return {
		id: "s1",
		projectId: "p1",
		projectName: "Backend",
		userId: "u1",
		memberName: "Nadia",
		month: "2026-09-01",
		status: "submitted",
		submittedAt: "2026-10-01T09:00:00Z",
		countedBy: [],
		countedWhole: false,
		countedDays: [],
		takesContract: true,
		history: [],
		...overrides,
	};
}

function renderSection(role: "admin" | "viewer" = "admin") {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<MemoryRouter>
				<TimesheetsSection organisationId="o1" role={role} userId="u-me" />
			</MemoryRouter>
		</QueryClientProvider>,
	);
}

afterEach(cleanup);

describe("TimesheetsSection", () => {
	it("renders an approved sheet's frozen figures and a Reopen button for an admin", () => {
		state.sheets = [
			sheet({
				id: "s2",
				status: "approved",
				frozen: {
					worked: 160,
					expected: 160,
					balanceEnd: -12.3,
					entries: 20,
					absenceDays: 1,
					workedElsewhere: 24,
				},
			}),
		];
		renderSection("admin");

		expect(screen.getByText("Nadia")).toBeInTheDocument();
		expect(screen.getByText(/Backend/)).toBeInTheDocument();
		expect(
			screen.getByText(
				"160 h worked (24 h on other projects) · 160 h expected · balance −12.3 h at the close",
			),
		).toBeInTheDocument();
		expect(screen.getByRole("button", { name: /^Reopen/ })).toBeInTheDocument();
		expect(screen.queryByRole("button", { name: /^Approve/ })).not.toBeInTheDocument();
	});

	it("marks an approved sheet whose contract has changed since, and keeps Reopen", () => {
		// Decision 23: the month is still approved and locked, the frozen
		// figures are still the record; the mark says the terms moved and
		// names the way back. A current approval carries no mark.
		state.sheets = [
			sheet({
				id: "s2",
				status: "approved",
				frozen: { worked: 42.5, expected: 160, balanceEnd: -12.3, entries: 20, absenceDays: 1 },
				supersededAt: "2026-10-20T10:00:00Z",
				supersededBy: "u-admin",
				supersededByName: "Omar",
				history: [
					{ at: "2026-10-01T09:00:00Z", by: "u1", action: "submitted" },
					{ at: "2026-10-02T09:00:00Z", by: "u-admin", action: "approved" },
					{ at: "2026-10-20T10:00:00Z", by: "u-admin", action: "terms_changed" },
				],
			}),
			sheet({
				id: "s3",
				month: "2026-08-01",
				status: "approved",
				frozen: { worked: 1, expected: 1, balanceEnd: 0, entries: 1, absenceDays: 0 },
			}),
		];
		renderSection("admin");

		expect(screen.getAllByText("Changed since")).toHaveLength(1);
		expect(
			screen.getByText(/The contract, or the hours it counts, changed on Oct 20, 2026 by Omar/),
		).toBeInTheDocument();
		expect(screen.getByText(/reopen it to approve it as it is now/)).toBeInTheDocument();
		expect(screen.getAllByRole("button", { name: /^Reopen/ })).toHaveLength(2);
	});

	it("renders Approve and Ask for changes on a submitted sheet", () => {
		state.sheets = [sheet({ status: "submitted" })];
		renderSection("admin");

		expect(screen.getByText("Submitted")).toBeInTheDocument();
		expect(screen.getByText("Waiting on you")).toBeInTheDocument();
		expect(screen.getByRole("button", { name: /^Approve/ })).toBeInTheDocument();
		expect(screen.getByRole("button", { name: /^Ask for changes/ })).toBeInTheDocument();
	});

	it("says what would freeze before a month is approved", () => {
		state.sheets = [sheet({ status: "submitted" })];
		state.figures = {
			data: { worked: 150, expected: 160, balanceEnd: -10, entries: 20, absenceDays: 1.5 },
		};
		renderSection("admin");
		fireEvent.click(screen.getByRole("button", { name: /^Approve/ }));

		expect(
			screen.getByText("150 h worked · 160 h expected · balance −10 h at the close · 1.5 days off"),
		).toBeInTheDocument();
	});

	it("says that days on other projects lock too, whether or not anything was logged there", () => {
		state.sheets = [sheet({ status: "submitted" })];
		const figures = { worked: 8, expected: 8, balanceEnd: 0, entries: 1, absenceDays: 0 };
		const locks = /nobody can change Nadia's September 2026 hours on the other projects either/;
		state.figures = { data: { ...figures, countsOtherProjects: true } };
		renderSection("admin");
		fireEvent.click(screen.getByRole("button", { name: /^Approve/ }));
		expect(screen.getByText(locks)).toBeInTheDocument();

		cleanup();
		state.figures = { data: { ...figures, countsOtherProjects: false } };
		renderSection("admin");
		fireEvent.click(screen.getByRole("button", { name: /^Approve/ }));
		expect(screen.queryByText(locks)).not.toBeInTheDocument();
	});

	it("says whose contract counts the month too, on the row and before it is approved", () => {
		state.sheets = [sheet({ countedBy: ["Office"], countedWhole: true, takesContract: false })];
		state.figures = {
			data: { worked: 19, expected: null, balanceEnd: null, entries: 4, absenceDays: 0 },
		};
		const counted =
			"These hours are in the month on Office too, among its hours on other projects.";
		renderSection("admin");
		expect(screen.getByText(counted)).toBeInTheDocument();
		// A project that can have no contract leads to none.
		expect(screen.queryByRole("button", { name: /^Contract of/ })).not.toBeInTheDocument();
		fireEvent.click(screen.getByRole("button", { name: /^Approve/ }));
		expect(within(screen.getByRole("dialog")).getByText(counted)).toBeInTheDocument();
	});

	it("says why the figures cannot be read, and still lets the month be approved", () => {
		state.sheets = [sheet({ status: "submitted" })];
		state.figures = { error: new Error("A timer still runs in this month.") };
		renderSection("admin");
		fireEvent.click(screen.getByRole("button", { name: /^Approve/ }));

		expect(screen.getByRole("alert")).toHaveTextContent("A timer still runs in this month.");
		expect(screen.getByRole("button", { name: "Approve" })).toBeEnabled();
	});

	it("names a member the API could not, rather than showing their id", () => {
		state.sheets = [sheet({ memberName: undefined, projectName: undefined })];
		renderSection("admin");

		expect(screen.getByText("A former member")).toBeInTheDocument();
		expect(screen.queryByText("u1")).not.toBeInTheDocument();
	});

	it("shows a viewer the sheet with no actions", () => {
		state.sheets = [sheet({ status: "submitted" })];
		renderSection("viewer");

		expect(screen.getByText("Submitted")).toBeInTheDocument();
		expect(screen.queryByRole("button", { name: /^Approve/ })).not.toBeInTheDocument();
	});
});
