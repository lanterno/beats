/**
 * Time off: absences still to come and weekday holidays in one list by date,
 * a run of one type across a weekend or a holiday as one row counted in
 * halves, "Tomorrow" on the first row, next year's dates with their year,
 * the year's tally counting a half day as a half, a company holiday named
 * as one, and what a row opens. With a vacation entitlement the tally is the
 * API's year of it, read only for a year the entitlement counts.
 */
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Absence } from "@/entities/absence";
import type { AbsenceRequest } from "@/entities/organisation";
import type { Holiday, ProjectWithDuration, VacationYear } from "@/entities/project";
import { TimeOff, type TimeOffProps } from "./TimeOff";

const { hooks } = vi.hoisted(() => ({
	hooks: {
		absences: vi.fn(),
		holidays: vi.fn(),
		vacationYear: vi.fn(),
		requests: vi.fn<() => AbsenceRequest[]>(() => []),
		requestAbsence: vi.fn(),
		withdraw: vi.fn(),
	},
}));

vi.mock("@/entities/organisation", async () => {
	const actual =
		await vi.importActual<typeof import("@/entities/organisation")>("@/entities/organisation");
	return {
		...actual,
		useAbsenceRequests: () => ({ data: hooks.requests() }),
		useRequestAbsence: () => ({ mutate: hooks.requestAbsence, isPending: false }),
		useWithdrawAbsenceRequest: () => ({ mutate: hooks.withdraw, isPending: false }),
	};
});

vi.mock("@/entities/absence", async () => {
	const actual = await vi.importActual<typeof import("@/entities/absence")>("@/entities/absence");
	return {
		...actual,
		useAbsences: () => ({ data: hooks.absences(), isLoading: false, error: null }),
	};
});
vi.mock("@/entities/project", async () => {
	const actual = await vi.importActual<typeof import("@/entities/project")>("@/entities/project");
	return {
		...actual,
		useProjectHolidays: (_id: string, year: number) => ({ data: hooks.holidays(year) }),
		// Answers, and records the year asked for, only when the page lets it read.
		useVacationYear: (_id: string, year: number, options: { enabled?: boolean } = {}) =>
			options.enabled === false
				? { data: undefined, error: null }
				: { data: hooks.vacationYear(year), error: null },
		useHolidayRegions: () => ({
			data: [{ code: "CH", name: "Switzerland", subdivisions: [{ code: "ZH", name: "Zürich" }] }],
		}),
	};
});

// Thu Sep 10, 2026.
const TODAY = "2026-09-10";

function absence(date: string, type: Absence["type"], extra: Partial<Absence> = {}): Absence {
	return { id: `a-${date}`, projectId: "p1", date, type, halfDay: false, ...extra };
}

const ABSENCES: Absence[] = [
	// Earlier this year: in the tally, not in the list.
	absence("2026-03-03", "sick", { halfDay: true }),
	...["2026-07-06", "2026-07-07", "2026-07-08", "2026-07-09", "2026-07-10"].map((d) =>
		absence(d, "vacation"),
	),
	absence("2026-09-11", "vacation", { note: "Zürich trip" }),
	// Friday, then Monday (half) and Tuesday: one run across the weekend.
	absence("2026-10-06", "vacation"),
	absence("2026-10-02", "vacation"),
	absence("2026-10-05", "vacation", { halfDay: true }),
	// The next day, another type: its own row.
	absence("2026-10-07", "sick"),
	// Wednesday, Thursday, then Monday over Christmas on the Friday.
	absence("2026-12-23", "vacation"),
	absence("2026-12-24", "vacation"),
	absence("2026-12-28", "vacation"),
];

function holiday(date: string, name: string, source: Holiday["source"] = "region"): Holiday {
	return { date, name, source, given: true };
}

const HOLIDAYS: Record<number, Holiday[]> = {
	2026: [
		holiday("2026-08-01", "Swiss National Day"),
		holiday("2026-12-25", "Christmas Day"),
		holiday("2026-12-26", "St. Stephen's Day"),
	],
	2027: [holiday("2027-01-01", "New Year's Day")],
};

const PROJECT: ProjectWithDuration = {
	id: "p1",
	name: "Contract Co",
	color: "#5B9CF6",
	archived: false,
	goalOverrides: [],
	autostartRepos: [],
	kind: "day_job",
	contract: {
		terms: [
			{ effectiveFrom: "2026-01-05", scheduleType: "full_time", fullTimeHours: 42, percentage: 1 },
		],
		holidayCountry: "CH",
		holidaySubdivision: "ZH",
		openingBalanceHours: 0,
		companyHolidays: [],
		holidaysNotGiven: [],
	},
	totalMinutes: 0,
	weeklyMinutes: 0,
};

function renderTimeOff(overrides: Partial<TimeOffProps> = {}) {
	const props: TimeOffProps = {
		project: PROJECT,
		todayIso: TODAY,
		onBook: vi.fn(),
		onOpenAbsence: vi.fn(),
		onOpenWeek: vi.fn(),
		...overrides,
	};
	render(<TimeOff {...props} />, { wrapper: MemoryRouter });
	return props;
}

beforeEach(() => {
	hooks.vacationYear.mockReset();
	hooks.requestAbsence.mockReset();
	hooks.withdraw.mockReset();
	hooks.requests.mockReturnValue([]);
	hooks.absences.mockReturnValue(ABSENCES);
	hooks.holidays.mockImplementation((year: number) => HOLIDAYS[year] ?? []);
});
afterEach(cleanup);

describe("TimeOff", () => {
	it("books nothing where another project's contract counts the hours, and keeps what is there", async () => {
		const countedBy = {
			projectId: "p2",
			name: "Harbour Books",
			fromDay: "2026-08-03",
			assigned: true,
		};
		const organisation = { id: "o1", name: "Acme", contractManaged: false, countedBy };
		const { onOpenAbsence } = renderTimeOff({
			project: { ...PROJECT, contract: undefined, organisation } as ProjectWithDuration,
		});
		expect(screen.queryByRole("button", { name: "+ Book" })).not.toBeInTheDocument();
		expect(screen.getByRole("link", { name: "Harbour Books" })).toBeInTheDocument();
		// A day recorded before is still the person's to take away.
		await userEvent.click(screen.getByRole("button", { name: /Zürich trip/ }));
		expect(onOpenAbsence).toHaveBeenCalled();
	});

	it("books nothing either once the project's own contract is over, and does until then", () => {
		const countedBy = {
			projectId: "p2",
			name: "Harbour Books",
			fromDay: "2026-08-03",
			assigned: true,
		};
		const organisation = { id: "o1", name: "Acme", contractManaged: false, countedBy };
		const over = (endedOn: string) =>
			({
				...PROJECT,
				contract: { ...PROJECT.contract, endedOn },
				organisation,
			}) as ProjectWithDuration;
		renderTimeOff({ project: over("2026-08-02") });
		expect(screen.queryByRole("button", { name: "+ Book" })).not.toBeInTheDocument();
		expect(screen.getByRole("link", { name: "Harbour Books" })).toBeInTheDocument();
		cleanup();

		const fromDay = "2027-01-01";
		const later = { ...organisation, countedBy: { ...countedBy, fromDay } };
		renderTimeOff({
			project: { ...over("2026-12-31"), organisation: later } as ProjectWithDuration,
		});
		expect(screen.getByRole("button", { name: "+ Book" })).toBeInTheDocument();
	});

	it("lists what is coming by date, runs collapsed, holidays among them, and tallies the year", () => {
		renderTimeOff();
		const region = screen.getByRole("region", { name: "Time off" });
		const rows = within(region)
			.getAllByRole("listitem")
			.map((li) => li.textContent);

		expect(rows).toEqual([
			"Tomorrow · Fri Sep 11Vacation · Zürich tripvacation",
			"Fri Oct 2 – Tue Oct 6Vacation · 2½ daysvacation",
			"Wed Oct 7Sicksick",
			"Wed Dec 23 – Mon Dec 28Vacation · 3 daysvacation",
			// A Saturday holiday costs nothing and is not listed.
			"Fri Dec 25Christmas Day · public holiday · Zürichholiday",
			"Fri Jan 1, 2027New Year's Day · public holiday · Zürichholiday",
		]);
		// 5 in July, 1 + 2½ + 3 to come; a half day and a whole one sick.
		expect(region).toHaveTextContent("2026: 11½ d vacation booked · 1½ d sick");
		expect(region).not.toHaveTextContent("Public holidays appear once");
	});

	it("opens a run in the dialog on its days and a holiday's week in Days", async () => {
		const props = renderTimeOff();

		await userEvent.click(screen.getByRole("button", { name: /Fri Oct 2 – Tue Oct 6/ }));
		// One day of three is a half: the dialog starts on whole days, with no note.
		expect(props.onOpenAbsence).toHaveBeenCalledWith({
			from: "2026-10-02",
			through: "2026-10-06",
			initial: { type: "vacation", halfDay: false, note: "" },
		});
		await userEvent.click(screen.getByRole("button", { name: /Christmas Day/ }));
		expect(props.onOpenWeek).toHaveBeenCalledWith("2026-12-25");
	});

	it("names a company holiday as the employer's, and opens its week like any holiday", async () => {
		hooks.holidays.mockImplementation((year: number) =>
			year === 2026 ? [holiday("2026-12-24", "Christmas Eve", "company")] : [],
		);
		hooks.absences.mockReturnValue([]);
		const props = renderTimeOff();

		const row = screen.getByRole("button", { name: /Christmas Eve/ });
		expect(row).toHaveTextContent("Christmas Eve · company holiday");
		expect(row).not.toHaveTextContent("public holiday");
		expect(row).not.toHaveTextContent("Zürich");
		await userEvent.click(row);
		expect(props.onOpenWeek).toHaveBeenCalledWith("2026-12-24");
	});

	it("counts the year against the entitlement when the contract has one", () => {
		const opening: VacationYear = {
			year: 2026,
			accrued: null,
			carriedIn: 0,
			available: 12,
			booked: 11.5,
			remaining: 0.5,
		};
		hooks.vacationYear.mockReturnValue(opening);
		const contract = PROJECT.contract;
		if (!contract) throw new Error("the fixture has a contract");
		renderTimeOff({
			project: {
				...PROJECT,
				contract: {
					...contract,
					vacation: { daysPerYear: 25, carryOver: "all", openingOn: "2026-03-02", openingDays: 12 },
				},
			},
		});
		const region = screen.getByRole("region", { name: "Time off" });

		expect(hooks.vacationYear).toHaveBeenCalledWith(2026);
		// The vacation figure is the API's; sick days stay the recorded count.
		expect(region).toHaveTextContent("2026: 11½ of 12 d vacation · ½ left · 1½ d sick");
		expect(region).toHaveTextContent("12 d left on Mar 2");
		expect(region).not.toHaveTextContent("booked");
	});

	it("keeps the plain tally, and reads nothing, for a year before the entitlement counts", () => {
		const contract = PROJECT.contract;
		if (!contract) throw new Error("the fixture has a contract");
		renderTimeOff({
			project: {
				...PROJECT,
				contract: {
					...contract,
					vacation: { daysPerYear: 25, carryOver: "all", openingOn: "2027-01-04", openingDays: 25 },
				},
			},
		});
		const region = screen.getByRole("region", { name: "Time off" });

		expect(hooks.vacationYear).not.toHaveBeenCalled();
		expect(region).toHaveTextContent("2026: 11½ d vacation booked · 1½ d sick");
	});

	it("asks instead of booking on a managed assignment, and lists my requests", async () => {
		const MANAGED = {
			...PROJECT,
			organisation: {
				id: "o1",
				name: "Acme",
				sharedFrom: "2026-03-04T00:00:00Z",
				contractManaged: true,
			},
		};
		hooks.requests.mockReturnValue([
			{
				id: "r1",
				projectId: "p1",
				userId: "u1",
				date: "2026-09-21",
				type: "vacation",
				halfDay: false,
				status: "pending",
				requestedAt: "2026-09-09T08:00:00Z",
			},
			{
				id: "r2",
				projectId: "p1",
				userId: "u1",
				date: "2026-09-14",
				type: "sick",
				halfDay: false,
				status: "declined",
				requestedAt: "2026-09-01T08:00:00Z",
				decidedAt: "2026-09-02T08:00:00Z",
				decidedBy: "boss",
				comment: "come in anyway",
			},
			// Another project's request stays out of this panel.
			{
				id: "r3",
				projectId: "p2",
				userId: "u1",
				date: "2026-09-15",
				type: "other",
				halfDay: false,
				status: "pending",
				requestedAt: "2026-09-08T08:00:00Z",
			},
		]);
		const props = renderTimeOff({ project: MANAGED });
		const region = screen.getByRole("region", { name: "Time off" });

		expect(within(region).queryByRole("button", { name: "+ Book" })).not.toBeInTheDocument();
		const ask = within(region).getByRole("button", { name: "Ask for time off" });

		// A pending request carries Withdraw; a declined one its status and the comment.
		const rows = within(within(region).getByRole("list", { name: "Time off requests" }))
			.getAllByRole("listitem")
			.map((li) => li.textContent);
		expect(rows).toHaveLength(2);
		expect(rows[0]).toContain("Mon Sep 21");
		expect(rows[0]).toContain("Withdraw");
		expect(rows[1]).toContain("declined");
		expect(rows[1]).toContain("come in anyway");

		await userEvent.click(within(region).getByRole("button", { name: "Withdraw" }));
		expect(hooks.withdraw).toHaveBeenCalledWith(["r1"], expect.anything());

		// An absence row no longer opens the change dialog.
		expect(
			within(region).queryByRole("button", { name: /Fri Oct 2 – Tue Oct 6/ }),
		).not.toBeInTheDocument();

		// The dialog hands the typed values to useRequestAbsence's mutate.
		await userEvent.click(ask);
		const dialog = screen.getByRole("dialog", { name: "Ask for time off" });
		expect(dialog).toHaveTextContent(
			"Whoever decides it reads this note: an owner, an admin or your team's manager. The organisation's record never shows it.",
		);
		await userEvent.click(within(dialog).getByRole("button", { name: "Sick" }));
		await userEvent.click(within(dialog).getByRole("checkbox", { name: "Half day" }));
		await userEvent.type(within(dialog).getByLabelText("Note"), "flu");
		// Over a weekend, and up to the day already waiting: neither is asked for.
		fireEvent.change(within(dialog).getByLabelText("Through"), { target: { value: "2026-09-21" } });
		fireEvent.change(within(dialog).getByLabelText("From"), { target: { value: "2026-09-17" } });
		await userEvent.click(within(dialog).getByRole("button", { name: "Ask" }));
		expect(hooks.requestAbsence).toHaveBeenCalledWith(
			{
				projectId: "p1",
				dates: ["2026-09-17", "2026-09-18"],
				type: "sick",
				halfDay: true,
				note: "flu",
			},
			expect.anything(),
		);
		expect(props.onBook).not.toHaveBeenCalled();
	});

	it("says nothing is booked, and that holidays wait for a region", () => {
		hooks.absences.mockReturnValue([]);
		hooks.holidays.mockReturnValue([]);
		renderTimeOff({ project: { ...PROJECT, contract: undefined } });
		const region = screen.getByRole("region", { name: "Time off" });

		expect(region).toHaveTextContent("Nothing booked yet in 2026");
		expect(region).toHaveTextContent("Public holidays appear once the contract has a region.");
	});
});
