/**
 * The rail's Organisation panel by what the project is: an organisation's
 * project names its owner and links to what they see; a personal one offers
 * to connect only while the member belongs to an organisation, and never
 * when it is billed to a client, which the API would refuse.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Membership, Timesheet } from "@/entities/organisation";
import type { ProjectWithDuration } from "@/entities/project";
import { OrganisationPanel } from "./OrganisationPanel";

const { hooks } = vi.hoisted(() => ({
	hooks: {
		memberships: vi.fn<() => Membership[]>(() => []),
		timesheets: vi.fn<() => Timesheet[]>(() => []),
		submit: vi.fn(),
		beats: vi.fn<() => unknown[]>(() => []),
		projects: vi.fn<() => unknown[]>(() => []),
	},
}));

vi.mock("@/entities/organisation", async () => {
	const actual =
		await vi.importActual<typeof import("@/entities/organisation")>("@/entities/organisation");
	return {
		...actual,
		useMemberships: () => ({ data: hooks.memberships() }),
		useTimesheets: () => ({ data: hooks.timesheets() }),
		useSubmitTimesheet: () => ({ mutate: hooks.submit, isPending: false }),
	};
});

vi.mock("@/entities/project", async () => ({
	...(await vi.importActual<object>("@/entities/project")),
	useProjects: () => ({ data: hooks.projects() }),
}));

vi.mock("@/entities/session", async () => {
	const actual = await vi.importActual<typeof import("@/entities/session")>("@/entities/session");
	return { ...actual, useAllBeats: () => ({ data: hooks.beats() }) };
});

const ACME: Membership = {
	userId: "u-me",
	organisation: {
		id: "o1",
		name: "Acme",
		weekStart: "monday",
		timezone: "Europe/Zurich",
		createdAt: "2026-01-01T00:00:00Z",
	},
	role: "member",
	joinedAt: "2026-03-04T00:00:00Z",
};

const PERSONAL: ProjectWithDuration = {
	id: "p1",
	name: "Garden",
	color: "#888",
	archived: false,
	goalOverrides: [],
	autostartRepos: [],
	kind: "side_project",
	totalMinutes: 0,
	weeklyMinutes: 0,
	effectiveGoalOverridden: false,
};

function renderPanel(project: ProjectWithDuration, billed = false) {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<MemoryRouter>
				<OrganisationPanel project={project} todayIso="2026-10-24" billed={billed} />
			</MemoryRouter>
		</QueryClientProvider>,
	);
}

describe("OrganisationPanel", () => {
	beforeEach(() => {
		vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-10-24T10:00:00Z") });
		hooks.memberships.mockReturnValue([]);
		hooks.timesheets.mockReturnValue([]);
		hooks.submit.mockReset();
		hooks.beats.mockReturnValue([]);
		hooks.projects.mockReturnValue([]);
	});
	afterEach(() => {
		cleanup();
		vi.useRealTimers();
	});

	it("names the owner of an organisation's project and links to what they see", () => {
		renderPanel({
			...PERSONAL,
			organisation: {
				id: "o1",
				name: "Acme",
				sharedFrom: "2026-03-03T23:00:00Z",
				contractManaged: false,
			},
		});
		const panel = screen.getByRole("region", { name: "Organisation" });
		expect(panel).toHaveTextContent(/Acme owns this project/);
		expect(screen.getByRole("link", { name: "What Acme can see" })).toHaveAttribute(
			"href",
			"/organisations/o1/visible",
		);
	});

	it("dates what the owner sees only where a day was kept back", () => {
		const organisation = {
			id: "o1",
			name: "Acme",
			sharedFrom: "2026-10-20T09:00:00Z",
			contractManaged: false,
		};
		hooks.memberships.mockReturnValue([ACME]);
		renderPanel({ ...PERSONAL, organisation });
		// Put on it on the 20th, and a day logged from before is Acme's too.
		const panel = screen.getByRole("region", { name: "Organisation" });
		expect(panel).toHaveTextContent("every hour you log on it, earlier days included");
		expect(panel).not.toHaveTextContent(/Oct 20/);
		expect(panel).toHaveTextContent("No month to submit yet.");
		cleanup();

		// Midnight in Tokyo: the day is the API's, whatever the instant is here.
		const connected = {
			...organisation,
			privateBefore: "2026-03-04",
			privateBeforeAt: "2026-03-03T15:00:00Z",
		};
		renderPanel({ ...PERSONAL, organisation: connected });
		expect(screen.getByRole("region", { name: "Organisation" })).toHaveTextContent(
			"your hours on it since Mar 4, 2026, and nothing from before",
		);
		cleanup();

		// Merged into a project Acme already had: rows of its record lie before that day.
		hooks.beats.mockReturnValue([
			{
				project_id: "p1",
				organisation_id: "o1",
				start: "2026-02-05T09:00:00Z",
				end: "2026-02-05T13:00:00Z",
			},
		]);
		renderPanel({ ...PERSONAL, organisation: connected });
		expect(screen.getByRole("region", { name: "Organisation" })).toHaveTextContent(
			"since Mar 4, 2026, and those from before that were already its record",
		);
	});

	it("gives the time where the project was shared from the middle of a day", () => {
		const at = new Date(2026, 9, 24, 4, 58, 12, 345);
		renderPanel({
			...PERSONAL,
			organisation: {
				id: "o1",
				name: "Acme",
				sharedFrom: at.toISOString(),
				privateBefore: "2026-10-24",
				privateBeforeAt: at.toISOString(),
				contractManaged: false,
			},
		});
		expect(screen.getByRole("region", { name: "Organisation" })).toHaveTextContent(
			"your hours on it since Oct 24, 2026 at 04:58, and nothing from before",
		);
	});

	it("lists my timesheets with what approval froze, and offers only unsettled ended months", () => {
		const sheet = (overrides: Partial<Timesheet>): Timesheet => ({
			id: "t",
			projectId: "p1",
			userId: "u-me",
			month: "2026-08-01",
			status: "submitted",
			submittedAt: "2026-09-01T08:00:00Z",
			countedBy: [],
			countedWhole: false,
			countedDays: [],
			takesContract: true,
			history: [],
			...overrides,
		});
		hooks.timesheets.mockReturnValue([
			sheet({
				id: "t-aug",
				month: "2026-08-01",
				status: "approved",
				frozen: { worked: 42.5, expected: 44, balanceEnd: -1.5, entries: 61, absenceDays: 2 },
			}),
			sheet({ id: "t-sep", month: "2026-09-01", status: "submitted" }),
			// Another project's sheet stays out of this panel.
			sheet({ id: "t-other", projectId: "p2", month: "2026-07-01" }),
			// So does somebody else's, which a decider is answered with.
			sheet({ id: "t-theirs", userId: "u-ada", month: "2026-06-01" }),
		]);
		hooks.memberships.mockReturnValue([{ ...ACME, role: "owner" }]);
		renderPanel({
			...PERSONAL,
			organisation: {
				id: "o1",
				name: "Acme",
				sharedFrom: "2026-03-03T23:00:00Z",
				contractManaged: true,
			},
		});
		const panel = screen.getByRole("region", { name: "Organisation" });

		expect(panel).toHaveTextContent("August 2026 — approved · 42.5 h");
		expect(panel).toHaveTextContent("September 2026 — submitted");
		expect(panel).toHaveTextContent(
			"Approval freezes the month and locks its days; a decider can reopen it.",
		);

		// Submitted and approved months are not offered again; open ended months are.
		const options = within(screen.getByRole("combobox", { name: "Month to submit" }))
			.getAllByRole("option")
			.map((o) => o.textContent);
		expect(options).not.toContain("September 2026");
		expect(options).not.toContain("August 2026");
		expect(options).toContain("July 2026");
		expect(options).not.toContain("October 2026");
		expect(panel).not.toHaveTextContent("June 2026 —");
		expect(options).toContain("June 2026");
	});

	it("submits the month that is shown once the one chosen before is in", () => {
		const project = {
			...PERSONAL,
			organisation: {
				id: "o1",
				name: "Acme",
				sharedFrom: "2026-07-03T23:00:00Z",
				contractManaged: false,
			},
		};
		hooks.memberships.mockReturnValue([ACME]);
		const panel = () => (
			<MemoryRouter>
				<OrganisationPanel project={project} todayIso="2026-10-24" />
			</MemoryRouter>
		);
		const { rerender } = render(panel());
		fireEvent.change(screen.getByLabelText("Month to submit"), {
			target: { value: "2026-08-01" },
		});
		fireEvent.click(screen.getByRole("button", { name: "Submit" }));
		hooks.timesheets.mockReturnValue([
			{
				id: "t-aug",
				projectId: "p1",
				userId: "u-me",
				month: "2026-08-01",
				status: "submitted",
				submittedAt: "2026-10-24T08:00:00Z",
				countedBy: [],
				countedWhole: false,
				countedDays: [],
				takesContract: true,
				history: [],
			},
		]);
		rerender(panel());
		expect(screen.getByLabelText("Month to submit")).toHaveDisplayValue("September 2026");
		fireEvent.click(screen.getByRole("button", { name: "Submit" }));
		expect(hooks.submit.mock.calls.map(([sent]) => sent.month)).toEqual([
			"2026-08-01",
			"2026-09-01",
		]);
	});

	it("offers a month once it has ended in the organisation's timezone, whatever the day is here", () => {
		vi.setSystemTime(new Date("2026-10-31T23:30:00Z"));
		hooks.memberships.mockReturnValue([ACME]);
		const organisation = {
			id: "o1",
			name: "Acme",
			sharedFrom: "2026-10-05T09:00:00Z",
			contractManaged: false,
		};
		renderPanel({ ...PERSONAL, organisation });
		// The page's day is still in October; in Zurich it is November.
		expect(screen.getByLabelText("Month to submit")).toHaveDisplayValue("October 2026");
	});

	it("offers to connect a personal project once the member belongs to an organisation", () => {
		hooks.memberships.mockReturnValue([ACME]);
		renderPanel(PERSONAL);
		expect(screen.getByRole("button", { name: "Connect to Acme…" })).toBeInTheDocument();
	});

	it("says before a connect which contract would count the hours, from the later of the two days", () => {
		hooks.memberships.mockReturnValue([ACME]);
		const terms = [{ effectiveFrom: "2026-01-05", scheduleType: "custom", weeklyHours: 40 }];
		const organisation = { id: "o1", name: "Acme", reach: {} };
		hooks.projects.mockReturnValue([
			{ id: "p2", name: "Office", contract: { terms }, organisation },
		]);
		renderPanel(PERSONAL);
		fireEvent.click(screen.getByRole("button", { name: "Connect to Acme…" }));
		// Shared from today, which is after the contract's first day.
		expect(screen.getByRole("dialog")).toHaveTextContent(
			"From Oct 24, 2026, the contract on Office counts these hours too.",
		);
	});

	it("asks for the month of the contract that counts these hours only while the person is on it", () => {
		hooks.memberships.mockReturnValue([ACME]);
		const counted = (assigned: boolean) => ({
			...PERSONAL,
			organisation: {
				id: "o1",
				name: "Acme",
				sharedFrom: "2026-03-03T23:00:00Z",
				contractManaged: false,
				countedBy: { projectId: "p2", name: "Office", fromDay: "2026-08-03", assigned },
			},
		});
		renderPanel(counted(true));
		expect(screen.getByText(/Submit its month as well\./)).toBeInTheDocument();
		cleanup();
		renderPanel(counted(false));
		expect(screen.getByText(/the contract on Office counts these hours too/)).toBeInTheDocument();
		expect(screen.queryByText(/Submit its month/)).not.toBeInTheDocument();
	});

	it("offers nothing without an active membership, or on a billed project", () => {
		hooks.memberships.mockReturnValue([
			{ ...ACME, leftAt: "2026-09-30T00:00:00Z", leftReason: "left" },
		]);
		renderPanel(PERSONAL);
		expect(screen.queryByRole("region", { name: "Organisation" })).not.toBeInTheDocument();

		cleanup();
		hooks.memberships.mockReturnValue([ACME]);
		renderPanel(PERSONAL, true);
		expect(screen.queryByRole("region", { name: "Organisation" })).not.toBeInTheDocument();
	});
});
