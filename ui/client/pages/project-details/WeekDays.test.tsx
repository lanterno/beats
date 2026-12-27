/**
 * The open week's days: today open and the others toggled by click and
 * keyboard, a governed day's figure and its delta, a day off with its tint,
 * the folded weekend, the running beat's live row, ‹ › and Today, the
 * session actions reachable without a mouse, each session's focus mark, and
 * the hours added to a day by hand.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ContractDay, ContractWeek, ProjectWithDuration } from "@/entities/project";
import type { Session } from "@/entities/session";
import { WeekDays, type WeekDaysProps } from "./WeekDays";

const { hooks } = vi.hoisted(() => ({
	hooks: {
		useSessions: vi.fn(),
		updateSession: vi.fn(),
		deleteSession: vi.fn(),
		useFocusScores: vi.fn(),
		refreshFocusScores: vi.fn(),
		timesheets: vi.fn<() => unknown[]>(() => []),
		projects: vi.fn<() => unknown[]>(() => []),
		navigationType: "PUSH",
	},
}));

vi.mock("react-router", () => ({ useNavigationType: () => hooks.navigationType }));

vi.mock("@/entities/session", async () => {
	const actual = await vi.importActual<typeof import("@/entities/session")>("@/entities/session");
	return {
		...actual,
		useSessions: () => hooks.useSessions(),
		useUpdateSession: () => ({ mutateAsync: hooks.updateSession, isPending: false }),
		useDeleteSession: () => ({ mutateAsync: hooks.deleteSession, isPending: false }),
	};
});
vi.mock("@/entities/project", async () => {
	const actual = await vi.importActual<typeof import("@/entities/project")>("@/entities/project");
	return { ...actual, useProjects: () => ({ data: hooks.projects() }) };
});
vi.mock("@/entities/intelligence", () => ({
	useFocusScores: (weekOf?: string) => hooks.useFocusScores(weekOf),
	useRefreshFocusScores: () => hooks.refreshFocusScores,
}));
vi.mock("@/entities/assistant-note", async () => {
	const actual = await vi.importActual<typeof import("@/entities/assistant-note")>(
		"@/entities/assistant-note",
	);
	return { ...actual, useSessionNotes: () => new Map() };
});
vi.mock("@/entities/organisation", () => ({
	useMemberships: () => ({ data: [{ userId: "me", organisation: { id: "o1" } }] }),
	useTimesheets: () => ({ data: hooks.timesheets() }),
}));
vi.mock("@/entities/planning", () => ({
	useProjectPlannedByWeek: () => ({ byMondayIso: new Map([["2026-09-07", 28]]) }),
}));
vi.mock("@/entities/github", () => ({
	useProjectGitActivityByWeek: () => ({ byMondayIso: new Map([["2026-09-07", 9]]) }),
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const TODAY = "2026-09-10";
const WEEK_OF = "2026-09-07";

const PROJECT: ProjectWithDuration = {
	id: "p1",
	name: "Contract Co",
	color: "#5B9CF6",
	archived: false,
	goalOverrides: [],
	autostartRepos: [],
	kind: "day_job",
	githubRepo: "acme/backend",
	contract: {
		terms: [
			{
				effectiveFrom: "2026-01-05",
				scheduleType: "part_time",
				fullTimeHours: 42,
				percentage: 0.8,
			},
		],
		openingBalanceHours: 0,
		companyHolidays: [],
		holidaysNotGiven: [],
	},
	totalMinutes: 0,
	weeklyMinutes: 0,
};

/** A local wall-clock moment on a day of the open week, as the API's UTC ISO. */
function at(day: number, hour: number, minute: number): string {
	return new Date(2026, 8, day, hour, minute).toISOString();
}

function session(
	id: string,
	start: string,
	minutes: number,
	extra: Partial<Session> = {},
): Session {
	return {
		id,
		projectId: "p1",
		startTime: start,
		endTime: new Date(new Date(start).getTime() + minutes * 60_000).toISOString(),
		duration: minutes,
		note: "",
		tags: [],
		...extra,
	};
}

const SESSIONS = [
	session("mon1", at(7, 8, 52), 168),
	session("mon2", at(7, 12, 30), 155),
	session("mon3", at(7, 15, 20), 104),
	session("thu", at(10, 8, 47), 185, { note: "standup, PR reviews", tags: ["review"] }),
];

const PER_DAY = 6.72;
function days(patches: Record<number, Partial<ContractDay>>): ContractDay[] {
	return [0, 1, 2, 3, 4, 5, 6].map((i) => ({
		date: `2026-09-${String(7 + i).padStart(2, "0")}`,
		expected: i < 5 ? PER_DAY : 0,
		worked: 0,
		...patches[i],
	}));
}
const CONTRACT_WEEK: ContractWeek = {
	weekOf: WEEK_OF,
	expected: 26.88,
	worked: 10.5,
	remaining: 16.38,
	days: days({
		0: { worked: 7.1 },
		3: { worked: 3.4 },
		4: { expected: 0, absence: { type: "vacation", halfDay: false, note: "Zürich trip" } },
	}),
};

function renderDays(overrides: Partial<WeekDaysProps> = {}) {
	const props: WeekDaysProps = {
		project: PROJECT,
		todayIso: TODAY,
		weekOf: WEEK_OF,
		onWeekChange: vi.fn(),
		contractWeek: CONTRACT_WEEK,
		running: null,
		onChangeAbsence: vi.fn(),
		...overrides,
	};
	render(
		<QueryClientProvider client={new QueryClient()}>
			<WeekDays {...props} />
		</QueryClientProvider>,
	);
	return props;
}

/** A day's toggle, named by the day ("Mon 7"). */
function row(name: string) {
	return screen.getByRole("button", { name: new RegExp(`^${name} \\d`) });
}

/** The whole day row around its toggle: the name, what happened, the figure. */
function dayRow(name: string) {
	return row(name).closest("[data-day]");
}

beforeEach(() => {
	hooks.useSessions.mockReturnValue({ data: SESSIONS, refetch: vi.fn() });
	hooks.updateSession.mockReset();
	hooks.deleteSession.mockReset();
	hooks.refreshFocusScores.mockReset();
	const components = { length: 1, peak_hours: 1, fragmentation: 1 };
	hooks.useFocusScores.mockReturnValue({
		data: [
			{ beat_id: "mon1", score: 61, components },
			{ beat_id: "thu", score: 74, components },
		],
	});
});
afterEach(cleanup);

describe("WeekDays", () => {
	it("opens today by default and the other days on click, Enter and Space", async () => {
		renderDays();
		const region = screen.getByRole("region", { name: "Days" });
		expect(region).toHaveTextContent("Sep 7 – 13 · W37");

		const thu = row("Thu");
		expect(thu).toHaveAttribute("aria-expanded", "true");
		expect(thu).toHaveTextContent("today");
		expect(region).toHaveTextContent("08:47 → 11:52");
		expect(region).toHaveTextContent("standup, PR reviews");
		expect(region).toHaveTextContent("#review");
		expect(region).toHaveTextContent("◦ 74");
		expect(region).toHaveTextContent("3h 05m");

		const mon = row("Mon");
		expect(mon).toHaveAttribute("aria-expanded", "false");
		expect(region).not.toHaveTextContent("08:52 → 11:40");
		await userEvent.click(mon);
		expect(mon).toHaveAttribute("aria-expanded", "true");
		expect(region).toHaveTextContent("08:52 → 11:40");

		mon.focus();
		await userEvent.keyboard("{Enter}");
		expect(mon).toHaveAttribute("aria-expanded", "false");
		await userEvent.keyboard(" ");
		expect(mon).toHaveAttribute("aria-expanded", "true");
	});

	it("reads each day's figure off the contract week, tints a day off and folds the weekend", () => {
		const props = renderDays();
		const region = screen.getByRole("region", { name: "Days" });

		expect(dayRow("Mon")).toHaveTextContent("3 sessions");
		expect(dayRow("Mon")).toHaveTextContent("7.1 of 6.7+0.4");
		// Today is not closed: the figure, no delta yet.
		expect(dayRow("Thu")).toHaveTextContent("3.4 of 6.7");
		expect(dayRow("Thu")).not.toHaveTextContent("−3.3");
		expect(region).toHaveTextContent("— of 6.7");

		const fri = within(region).getByText("· Zürich trip").closest("[data-day]");
		expect(fri).toHaveTextContent("Vacation · Zürich trip");
		expect(fri).toHaveTextContent("nothing expected");
		screen.getByRole("button", { name: "Change" }).click();
		expect(props.onChangeAbsence).toHaveBeenCalledWith("2026-09-11", {
			type: "vacation",
			halfDay: false,
			note: "Zürich trip",
		});

		expect(region).toHaveTextContent("Sat–Sun 12–13");
		expect(region).not.toHaveTextContent(/Sun\s*13\b/);
		expect(region).toHaveTextContent("Planned 28 h");
		expect(region).toHaveTextContent("9 commits");
	});

	it("keeps Change its own control on a day off that also has sessions", async () => {
		// Monday: sick half a day, and 7.1 h worked around it.
		const props = renderDays({
			contractWeek: {
				...CONTRACT_WEEK,
				days: days({
					0: { worked: 7.1, expected: 3.36, absence: { type: "sick", halfDay: true } },
					3: { worked: 3.4 },
				}),
			},
		});
		const mon = row("Mon");
		const change = screen.getByRole("button", { name: "Change" });

		change.focus();
		await userEvent.keyboard("{Enter}");
		expect(props.onChangeAbsence).toHaveBeenCalledTimes(1);
		expect(mon).toHaveAttribute("aria-expanded", "false");

		await userEvent.click(change);
		expect(props.onChangeAbsence).toHaveBeenCalledTimes(2);
		expect(mon).toHaveAttribute("aria-expanded", "false");
	});

	it("offers Book time off on a governed weekday with nothing off, next after the day by keyboard", async () => {
		const onBookTimeOff = vi.fn();
		renderDays({ onBookTimeOff });
		// Friday is already off; its row changes the absence instead.
		expect(screen.queryByRole("button", { name: /Book time off on Fri/ })).not.toBeInTheDocument();

		row("Tue").focus();
		await userEvent.tab();
		expect(screen.getByRole("button", { name: "Add hours on Tue 8" })).toHaveFocus();
		await userEvent.tab();
		const book = screen.getByRole("button", { name: "Book time off on Tue 8" });
		expect(book).toHaveFocus();
		await userEvent.keyboard("{Enter}");
		expect(onBookTimeOff).toHaveBeenCalledWith("2026-09-08");
		expect(row("Tue")).toHaveAttribute("aria-expanded", "false");
	});

	it("keeps today's own row when today is on the weekend", () => {
		renderDays({ todayIso: "2026-09-13" });
		expect(screen.getByRole("region", { name: "Days" })).toHaveTextContent("Sun 13 today");
		expect(screen.getByRole("region", { name: "Days" })).not.toHaveTextContent("Sat–Sun");
	});

	it("shows the running beat as a live row on today and in the foot", () => {
		renderDays({ running: { since: at(10, 13, 10) } });
		const region = screen.getByRole("region", { name: "Days" });
		expect(dayRow("Thu")).toHaveTextContent("1 session · running");
		expect(region).toHaveTextContent("13:10 → now");
		expect(region).toHaveTextContent("Timer running since 13:10");
	});

	it("says of a timer left running since an earlier day which day that was", () => {
		renderDays({ running: { since: at(9, 8, 10) } });
		expect(screen.getByRole("region", { name: "Days" })).toHaveTextContent(
			"Timer running since Sep 9, 2026 at 08:10",
		);
	});

	it("adds hours on an empty past day, and gives the focus back to the day", async () => {
		renderDays();
		await userEvent.click(screen.getByRole("button", { name: "Add hours on Wed 9" }));
		const form = screen.getByRole("group", { name: "Log a session" });
		expect(form).toHaveFocus();
		expect(within(form).getByLabelText("Start")).toHaveValue("2026-09-09T09:00");

		await userEvent.click(within(form).getByRole("button", { name: "Close" }));
		expect(row("Wed")).toHaveFocus();
		expect(row("Wed")).toHaveAttribute("aria-expanded", "true");
		expect(screen.queryByRole("button", { name: /Add hours on Fri/ })).not.toBeInTheDocument();
	});

	it("splits an empty weekend that is over, so that each day takes its hours", async () => {
		renderDays({ weekOf: "2026-08-31", contractWeek: undefined });
		await userEvent.click(screen.getByRole("button", { name: "Add hours on Sat–Sun 5–6" }));
		expect(screen.getByRole("button", { name: "Add hours on Sat 5" })).toBeInTheDocument();
		expect(screen.getByRole("button", { name: "Add hours on Sun 6" })).toBeInTheDocument();
	});

	it("keeps an opened weekend two rows, so that shutting them does not drop the focus", async () => {
		renderDays({ weekOf: "2026-08-31", contractWeek: undefined });
		await userEvent.click(screen.getByRole("button", { name: /^Sat–Sun/ }));
		await userEvent.click(row("Sat"));
		await userEvent.click(row("Sun"));
		expect(row("Sun")).toHaveFocus();
	});

	it("adds no hours to a month of mine that is approved, whatever became of a colleague's", () => {
		const project = { ...PROJECT, organisation: { id: "o1", name: "Acme" } } as ProjectWithDuration;
		const sheet = { projectId: "p1", month: "2026-09-01", status: "approved" };
		hooks.timesheets.mockReturnValue([{ ...sheet, userId: "colleague" }]);
		renderDays({ project });
		expect(screen.getByRole("button", { name: "Add hours on Wed 9" })).toBeInTheDocument();
		cleanup();

		hooks.timesheets.mockReturnValue([{ ...sheet, userId: "me" }]);
		renderDays({ project });
		expect(screen.queryByRole("button", { name: /Add hours/ })).not.toBeInTheDocument();
		hooks.timesheets.mockReturnValue([]);
	});

	it("offers no day off on a day whose hours another project's contract counts", () => {
		const own = { ...PROJECT.contract, endedOn: "2026-09-09" };
		const organisation = { id: "o1", name: "Acme", contractManaged: false };
		const project = { ...PROJECT, contract: own, organisation } as ProjectWithDuration;
		const other = { ...PROJECT, id: "p2", organisation: { ...organisation, reach: {} } };
		const offered = () =>
			screen.queryAllByRole("button", { name: /^Book time off on/ }).map((b) => b.ariaLabel);
		renderDays({ project, onBookTimeOff: vi.fn() });
		expect(offered()).toContain("Book time off on Thu 10");
		cleanup();

		hooks.projects.mockReturnValue([other]);
		renderDays({ project, onBookTimeOff: vi.fn() });
		expect(offered()).toContain("Book time off on Tue 8");
		expect(offered()).not.toContain("Book time off on Thu 10");
		hooks.projects.mockReturnValue([]);
	});

	it("keeps a Saturday's row for hours on other projects, and says so in the day", async () => {
		renderDays({
			project: { ...PROJECT, organisation: { id: "o1", name: "Acme" } } as ProjectWithDuration,
			contractWeek: { ...CONTRACT_WEEK, days: days({ 5: { worked: 2.5, workedElsewhere: 2.5 } }) },
		});
		expect(dayRow("Sat")).toHaveTextContent("2.5 h elsewhere");
		await userEvent.click(row("Sat"));
		expect(screen.getByText("On other Acme projects").nextSibling).toHaveTextContent("2h 30m");
	});

	it("opens the day that was asked for beside today", () => {
		renderDays({ openDay: "2026-09-07" });
		expect(row("Mon")).toHaveAttribute("aria-expanded", "true");
		expect(row("Thu")).toHaveAttribute("aria-expanded", "true");
		expect(row("Tue")).toHaveAttribute("aria-expanded", "false");
	});

	it.each([
		["PUSH", 1],
		["POP", 0],
	])("on a %s scrolls to the day that was asked for %i times", (type, times) => {
		const scrollIntoView = vi.fn();
		Element.prototype.scrollIntoView = scrollIntoView;
		hooks.navigationType = type;
		renderDays({ openDay: "2026-09-07" });
		expect(scrollIntoView).toHaveBeenCalledTimes(times);
	});

	it("moves the open week with ‹ › and back with Today", async () => {
		const props = renderDays();
		await userEvent.click(screen.getByRole("button", { name: "Previous week" }));
		expect(props.onWeekChange).toHaveBeenLastCalledWith("2026-08-31");
		await userEvent.click(screen.getByRole("button", { name: "Next week" }));
		expect(props.onWeekChange).toHaveBeenLastCalledWith("2026-09-14");
		expect(screen.queryByRole("button", { name: "Today" })).not.toBeInTheDocument();
		cleanup();

		const past = renderDays({ weekOf: "2026-08-31", contractWeek: undefined });
		await userEvent.click(screen.getByRole("button", { name: "Today" }));
		expect(past.onWeekChange).toHaveBeenLastCalledWith("2026-09-07");
	});

	it("keeps edit and delete reachable by keyboard, with a confirm before deleting", async () => {
		hooks.deleteSession.mockResolvedValue(undefined);
		renderDays();

		await userEvent.click(screen.getByRole("button", { name: "Delete session" }));
		await userEvent.click(screen.getByRole("button", { name: "Delete" }));
		expect(hooks.deleteSession).toHaveBeenCalledWith("thu");

		await userEvent.click(screen.getByRole("button", { name: "Edit session" }));
		expect(screen.getByLabelText("Start")).toBeInTheDocument();
	});

	it("marks a session with its focus score on any day of the open week, not only today", async () => {
		renderDays();
		const region = screen.getByRole("region", { name: "Days" });
		expect(hooks.useFocusScores).toHaveBeenCalledWith(WEEK_OF);
		expect(region).toHaveTextContent("◦ 74");
		expect(region).not.toHaveTextContent("◦ 61");

		await userEvent.click(row("Mon"));
		expect(region).toHaveTextContent("◦ 61");
	});

	it("refreshes the focus scores after a session is deleted or edited", async () => {
		hooks.deleteSession.mockResolvedValue(undefined);
		hooks.updateSession.mockResolvedValue(undefined);
		renderDays();

		await userEvent.click(screen.getByRole("button", { name: "Delete session" }));
		await userEvent.click(screen.getByRole("button", { name: "Delete" }));
		await waitFor(() => expect(hooks.refreshFocusScores).toHaveBeenCalledTimes(1));

		await userEvent.click(screen.getByRole("button", { name: "Edit session" }));
		await userEvent.click(screen.getByRole("button", { name: "Save" }));
		expect(hooks.updateSession).toHaveBeenCalledTimes(1);
		await waitFor(() => expect(hooks.refreshFocusScores).toHaveBeenCalledTimes(2));
	});

	it("shows worked alone on a project the contract does not govern, with nothing to book", () => {
		renderDays({
			onBookTimeOff: vi.fn(),
			project: { ...PROJECT, kind: "side_project", contract: undefined },
			contractWeek: undefined,
			ledgerWeek: {
				weekOf: WEEK_OF,
				worked: 10.5,
				days: [7.1, 0, 0, 3.4, 0, 0, 0],
				effectiveGoal: 8,
				effectiveGoalType: "target",
				effectiveGoalOverridden: false,
				contractExpected: null,
				balanceEnd: null,
				balanceMoved: null,
				notes: [],
				adjustments: [],
			},
		});
		expect(dayRow("Mon")).toHaveTextContent("7.1 h");
		expect(dayRow("Mon")).not.toHaveTextContent("of");
		expect(screen.getByRole("region", { name: "Days" })).not.toHaveTextContent("nothing expected");
		expect(screen.queryByRole("button", { name: /Book time off/ })).not.toBeInTheDocument();
	});
});
