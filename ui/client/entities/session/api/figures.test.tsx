/**
 * The figures worked out from all beats. Each was once a cached query of its
 * own, so after a write it showed the list as it was before the write, and a
 * page left open over midnight kept yesterday under Today.
 */
import { notifyManager, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { ApiBeat } from "@/shared/api";
import {
	sessionKeys,
	useAllCurrentWeekSessions,
	useLastWeekTotal,
	useProjectBreakdown,
	useStreaks,
	useThisWeekSessions,
	useTodaySessions,
	useWeeklySessionsByProject,
	useWeekMinutesByProject,
	useYesterdaySessions,
} from "./queries";

notifyManager.setScheduler((tell) => tell());

/** One hour from ten o'clock on a day of September 2026, local time. */
const beat = (day: number, project_id = "a"): ApiBeat => ({
	id: `${project_id}${day}`,
	project_id,
	tags: [],
	start: new Date(2026, 8, day, 10).toISOString(),
	end: new Date(2026, 8, day, 11).toISOString(),
});

let client: QueryClient;
const show = (beats: ApiBeat[]) => client.setQueryData(sessionKeys.allBeats(), beats);
const wrapper = ({ children }: { children: ReactNode }) => (
	<QueryClientProvider client={client}>{children}</QueryClientProvider>
);

beforeEach(() => {
	client = new QueryClient();
	vi.useFakeTimers();
	// Sunday evening: midnight begins a day, a week and no month.
	vi.setSystemTime(new Date(2026, 8, 13, 23, 59, 50));
});
afterEach(() => vi.useRealTimers());

it("follows a write and the local day", () => {
	show([beat(12), beat(13)]);
	const projects = [{ id: "a", name: "Acme" }] as Parameters<typeof useWeeklySessionsByProject>[0];
	const { result } = renderHook(
		() => {
			const chart = useWeeklySessionsByProject(projects).data ?? [];
			return {
				today: useTodaySessions().data?.map((s) => s.id),
				week: useThisWeekSessions().data?.map((s) => s.id),
				days: useAllCurrentWeekSessions().data?.map((d) => d.totalMinutes),
				chart: chart.map((d) => d.totalMinutes),
				marked: chart.findIndex((d) => d.isToday),
				lastWeek: useLastWeekTotal().data?.lastWeekMinutes,
				thisWeek: useProjectBreakdown("week").data,
				month: useProjectBreakdown("month").data,
				streak: useStreaks().data,
			};
		},
		{ wrapper },
	);
	expect(result.current.today).toEqual(["a13"]);

	act(() => void show([beat(11), beat(12), beat(13), beat(13, "b")]));
	expect(result.current).toEqual({
		today: ["a13", "b13"],
		week: ["a13", "b13", "a12", "a11"],
		days: [0, 0, 0, 0, 60, 60, 120],
		chart: [0, 0, 0, 0, 60, 60, 120],
		marked: 6,
		lastWeek: 0,
		thisWeek: [
			{ projectId: "a", minutes: 180 },
			{ projectId: "b", minutes: 60 },
		],
		month: [
			{ projectId: "a", minutes: 180 },
			{ projectId: "b", minutes: 60 },
		],
		streak: { current: 3, longest: 3 },
	});

	act(() => void vi.advanceTimersByTime(30_000));
	expect(result.current).toMatchObject({
		today: [],
		week: [],
		days: [0, 0, 0, 0, 0, 0, 0],
		marked: 0,
		lastWeek: 240,
		thisWeek: [],
		month: [
			{ projectId: "a", minutes: 180 },
			{ projectId: "b", minutes: 60 },
		],
		streak: { current: 0, longest: 3 },
	});
});

it("counts the running session up to now, on the day it started, and once when it stops", () => {
	vi.setSystemTime(new Date(2026, 8, 13, 0, 30));
	// Since half past ten on Saturday evening; now it is Sunday.
	const running = { ...beat(12, "b"), start: new Date(2026, 8, 12, 22, 30).toISOString() };
	const projects = [
		{ id: "a", name: "Acme" },
		{ id: "b", name: "Beta" },
	] as Parameters<typeof useWeeklySessionsByProject>[0];
	show([beat(12), { ...running, end: null }]);
	let renders = 0;
	const { result } = renderHook(
		() => {
			renders += 1;
			return {
				days: useAllCurrentWeekSessions().data?.map((d) => d.totalMinutes),
				chart: useWeeklySessionsByProject(projects).data?.map((d) => d.totalMinutes),
				byProject: Object.fromEntries(useWeekMinutesByProject().data ?? []),
				finished: useThisWeekSessions().data?.map((s) => s.id),
				streak: useStreaks().data?.longest,
			};
		},
		{ wrapper },
	);
	const of = (minutes: number) => ({
		days: [0, 0, 0, 0, 0, 60 + minutes, 0],
		chart: [0, 0, 0, 0, 0, 60 + minutes, 0],
		byProject: { a: 60, b: minutes },
	});
	expect(result.current).toEqual({ ...of(120), finished: ["a12"], streak: 1 });

	// A minute is one move for all of them, not one for each second.
	const before = renders;
	act(() => void vi.advanceTimersByTime(59_000));
	expect(renders).toBe(before);
	act(() => void vi.advanceTimersByTime(1_000));
	expect(result.current).toMatchObject(of(121));

	const end = new Date(2026, 8, 13, 0, 31).toISOString();
	act(() => void show([beat(12), { ...running, end }]));
	expect(result.current).toEqual({ ...of(121), finished: ["b12", "a12"], streak: 1 });
	act(() => void vi.advanceTimersByTime(120_000));
	expect(result.current).toMatchObject(of(121));
});

it("has Sunday's sessions as yesterday's on a Monday, when they are no longer the week's", () => {
	vi.setSystemTime(new Date(2026, 8, 14, 7));
	show([beat(12), beat(13), beat(14)]);
	const { result } = renderHook(
		() => [useYesterdaySessions().data, useThisWeekSessions().data].map((l) => l?.map((s) => s.id)),
		{ wrapper },
	);
	expect(result.current).toEqual([["a13"], ["a14"]]);
});
