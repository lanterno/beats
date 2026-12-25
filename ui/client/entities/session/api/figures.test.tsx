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
