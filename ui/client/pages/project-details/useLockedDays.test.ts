/**
 * The days an approved month has locked on a project of an organisation: every
 * other test of the page takes the API's word for them.
 */
import { renderHook } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import type { ProjectWithDuration } from "@/entities/project";
import { useLockedDays } from "./useLockedDays";

const { state } = vi.hoisted(() => ({
	state: { projects: [] as unknown[], sheets: [] as unknown[] },
}));

vi.mock("@/entities/organisation", () => ({
	useMemberships: () => ({ data: [{ userId: "me", organisation: { id: "o1" } }] }),
	useTimesheets: () => ({ data: state.sheets }),
}));
vi.mock("@/entities/project", async () => ({
	...(await vi.importActual<object>("@/entities/project")),
	useProjects: () => ({ data: state.projects }),
}));

const contract = (effectiveFrom: string, endedOn?: string) => ({
	terms: [{ effectiveFrom, scheduleType: "custom", weeklyHours: 40 }],
	endedOn,
});
const approved = (projectId: string, countedDays: unknown[] = []) => ({
	projectId,
	countedDays,
	userId: "me",
	month: "2026-11-01",
	status: "approved",
});

const DAYS = ["2026-11-04", "2026-11-09", "2026-11-16", "2026-11-23", "2026-12-01"];
function locked(project: object = {}): string[] {
	const organisation = { id: "o1", ...(project as { organisation?: object }).organisation };
	const { result } = renderHook(() =>
		useLockedDays({ id: "team", ...project, organisation } as ProjectWithDuration),
	);
	return DAYS.filter((day) => result.current(day));
}

beforeEach(() => {
	state.projects = [
		{
			id: "office",
			organisation: { id: "o1", reach: {} },
			contract: contract("2026-11-05", "2026-11-20"),
		},
	];
	state.sheets = [approved("office")];
});

it("locks the days the approved month's contract counts, after it ended too", () => {
	expect(locked()).toEqual(["2026-11-09", "2026-11-16"]);
	state.sheets = [];
	expect(locked()).toEqual([]);
});

it("leaves open what was kept back, and what the project's own contract covers", () => {
	expect(locked({ organisation: { privateBefore: "2026-11-10" } })).toEqual(["2026-11-16"]);
	expect(locked({ contract: contract("2026-11-10", "2026-11-30") })).toEqual(["2026-11-09"]);
});

it("keeps locked what the month was approved with, whatever its contract counts since", () => {
	state.projects = [];
	const run = { projectId: "team", first: "2026-11-09", last: "2026-11-16" };
	state.sheets = [approved("office", [run, { ...run, projectId: "other", last: "2026-11-30" }])];
	expect(locked()).toEqual(["2026-11-09", "2026-11-16"]);
});

it("takes the counting project's id from the API where that project is archived", () => {
	state.projects = [];
	const countedBy = { projectId: "office", fromDay: "2026-11-10" };
	expect(locked({ organisation: { countedBy } })).toEqual(["2026-11-16", "2026-11-23"]);
});
