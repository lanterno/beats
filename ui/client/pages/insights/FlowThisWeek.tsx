/**
 * FlowThisWeek — last 7 calendar days of flow scores as a bar chart.
 *
 * Backfills empty days so the chart width is constant — a missed day
 * reads as a clear gap rather than the bars sliding around. The user's
 * peak day across the window is annotated below.
 */
import { useMemo } from "react";
import { useFlowWindowsLastDays } from "@/entities/session";
import type { FlowWindow } from "@/shared/api";
import { aggregateFlowByDay, parseUtcIso } from "@/shared/lib";
import { Panel } from "@/shared/ui";
import { FOOTNOTE, LABEL, META } from "./styles";

const DAYS = 7;
const DAY_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

interface DayBucket {
	date: string;
	avg: number;
	count: number;
	label: string;
	isToday: boolean;
}

export function FlowThisWeek({
	projectId,
	editorRepo,
	editorLanguage,
	bundleId,
}: {
	projectId?: string;
	editorRepo?: string;
	editorLanguage?: string;
	bundleId?: string;
} = {}) {
	const filter =
		projectId || editorRepo || editorLanguage || bundleId
			? { projectId, editorRepo, editorLanguage, bundleId }
			: undefined;
	const { data: windows, isLoading } = useFlowWindowsLastDays(DAYS, filter);

	const buckets = useMemo<DayBucket[]>(() => {
		if (!windows) return [];

		// Index aggregations by local YYYY-MM-DD so we can backfill.
		const byDay = new Map(aggregateFlowByDay(windows).map((d) => [d.date, d]));

		const today = new Date();
		const todayStr = dateKey(today);
		const out: DayBucket[] = [];
		for (let i = DAYS - 1; i >= 0; i--) {
			const d = new Date(today);
			d.setDate(today.getDate() - i);
			const key = dateKey(d);
			const found = byDay.get(key);
			out.push({
				date: key,
				avg: found?.avg ?? 0,
				count: found?.count ?? 0,
				label: DAY_LABELS[d.getDay()],
				isToday: key === todayStr,
			});
		}
		return out;
	}, [windows]);

	if (isLoading) return null;
	const totalWindows = buckets.reduce((s, b) => s + b.count, 0);
	if (totalWindows === 0) return null;

	const peakIdx = buckets.reduce((best, cur, i, arr) => (cur.avg > arr[best].avg ? i : best), 0);
	const peak = buckets[peakIdx];
	const higherSince = scaleMovedOn(windows ?? []);

	return (
		<Panel padding="px-6 py-[22px]" className="space-y-3">
			<div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
				<p className={LABEL}>Flow this week</p>
				<p className={META}>last {DAYS} days</p>
			</div>

			{/* biome-ignore lint/a11y/useSemanticElements: <fieldset> is the rule's suggestion, but these group chart bars and filter chips rather than form controls, and fieldset's UA min-inline-size breaks the flex row. role="group" with an accessible name is the correct ARIA here. */}
			<div className="flex items-end gap-2 h-24" role="group" aria-label="Daily flow score">
				{buckets.map((b) => (
					<div key={b.date} className="flex-1 self-stretch flex flex-col items-center gap-1.5">
						<div className="relative w-full flex-1 flex items-end">
							<div
								className={`w-full rounded-t-md rounded-b-[3px] transition-all ${b.count === 0 ? "bg-muted" : b.isToday ? "bg-accent" : "bg-success/55"}`}
								style={{
									// Pin a 4px floor so days with very low scores still
									// have a visible mark, distinguishable from the no-data
									// bar (which uses the muted secondary color).
									height: `${Math.max(b.count === 0 ? 0 : 4, b.avg * 100)}%`,
								}}
								title={
									b.count === 0
										? `${b.date}: no data`
										: `${b.date}: ${Math.round(b.avg * 100)}/100 across ${b.count} windows`
								}
							/>
						</div>
						<div
							className={`text-[10px] tabular-nums ${b.isToday ? "text-accent-ink font-bold" : "text-muted-foreground font-medium"}`}
						>
							{b.label}
						</div>
					</div>
				))}
			</div>

			{peak.count > 0 && (
				<p className={FOOTNOTE}>
					Best day this week:{" "}
					<span className="text-foreground font-bold">{formatDate(peak.date)}</span> at{" "}
					{Math.round(peak.avg * 100)}/100.
				</p>
			)}
			{higherSince && (
				<p className={FOOTNOTE}>
					Scores read higher from {formatDate(higherSince)} on: the daemon was updated and no longer
					counts what it can't measure. The days before are on the old scale.
				</p>
			)}
		</Panel>
	);
}

/**
 * The local day from which the daemon scored by its newer formula, when readings from
 * before it are drawn beside them; null when all the days shown are on one scale. A
 * distraction is no reading and carries no version either way.
 */
export function scaleMovedOn(windows: FlowWindow[]): string | null {
	const readings = windows.filter((w) => w.dominant_category !== "drift");
	const starts = (newer: boolean) =>
		readings
			.filter((w) => (w.scoring_version ?? 1) >= 2 === newer)
			.map((w) => parseUtcIso(w.window_start).getTime());
	const newer = starts(true);
	const older = starts(false);
	if (newer.length === 0 || older.length === 0) return null;
	const moved = Math.min(...newer);
	return Math.min(...older) < moved ? dateKey(new Date(moved)) : null;
}

function dateKey(d: Date): string {
	const y = d.getFullYear();
	const m = String(d.getMonth() + 1).padStart(2, "0");
	const day = String(d.getDate()).padStart(2, "0");
	return `${y}-${m}-${day}`;
}

function formatDate(yyyymmdd: string): string {
	const [y, m, d] = yyyymmdd.split("-").map(Number);
	const date = new Date(y, m - 1, d);
	return date.toLocaleDateString(undefined, { weekday: "long" });
}
