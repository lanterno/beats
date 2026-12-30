/**
 * Sidebar Stats Component
 * Shows today, this week (with comparison), and streak at a glance. Today and
 * this week count the running session up to now.
 */
import { Flame } from "lucide-react";
import {
	useAllBeats,
	useAllCurrentWeekSessions,
	useLastWeekTotal,
	useStreaks,
} from "@/entities/session";
import { waitingFor } from "@/shared/api";
import { startOfDay } from "@/shared/lib";

export function SidebarStats() {
	// Every figure here is summed from the beats, so without them it says why
	// rather than showing nothing tracked (shared/api/reach.ts).
	const waiting = waitingFor(useAllBeats());
	const { data: dailySummary } = useAllCurrentWeekSessions();
	const { data: streaks } = useStreaks();
	const { data: lastWeek } = useLastWeekTotal();

	const today = startOfDay();

	const todayMinutes =
		dailySummary?.find((d) => d.date.toDateString() === today.toDateString())?.totalMinutes ?? 0;
	const weekMinutes = dailySummary?.reduce((sum, d) => sum + d.totalMinutes, 0) ?? 0;

	const todayHours = (todayMinutes / 60).toFixed(1);
	const weekHours = (weekMinutes / 60).toFixed(1);

	// Weekly comparison
	const lastWeekMinutes = lastWeek?.lastWeekMinutes ?? 0;
	let weekChange: { pct: number; direction: "up" | "down" } | null = null;
	if (lastWeekMinutes > 0 && weekMinutes > 0) {
		const pct = Math.round(((weekMinutes - lastWeekMinutes) / lastWeekMinutes) * 100);
		if (pct !== 0) {
			weekChange = { pct: Math.abs(pct), direction: pct > 0 ? "up" : "down" };
		}
	}

	const currentStreak = streaks?.current ?? 0;
	const longestStreak = streaks?.longest ?? 0;

	if (waiting === "unreachable" || waiting === "failed") {
		return (
			<p
				className="rounded-[1.125rem] bg-secondary px-3 py-2.5 text-center text-xs text-muted-foreground"
				role="status"
			>
				{waiting === "unreachable"
					? "Can't reach the server right now. The app keeps trying."
					: "Your totals could not be loaded."}
			</p>
		);
	}

	return (
		<div className="space-y-2">
			<div className="grid grid-cols-2 gap-2">
				<div className="rounded-[1.125rem] bg-secondary px-2 py-2.5 text-center">
					<p className="text-muted-foreground text-[9px] font-bold uppercase tracking-[0.14em] mb-0.5">
						Today
					</p>
					<p className="font-heading text-lg font-extrabold leading-tight text-foreground">
						{todayHours}h
					</p>
				</div>
				<div className="rounded-[1.125rem] bg-secondary px-2 py-2.5 text-center">
					<p className="text-muted-foreground text-[9px] font-bold uppercase tracking-[0.14em] mb-0.5">
						This week
					</p>
					<p className="font-heading text-lg font-extrabold leading-tight text-foreground">
						{weekHours}h
					</p>
					{weekChange && (
						<p className="text-[10px] font-mono text-muted-foreground mt-0.5">
							<span
								className={
									weekChange.direction === "up" ? "text-success-ink" : "text-muted-foreground"
								}
							>
								{weekChange.direction === "up" ? "↑" : "↓"} {weekChange.pct}%
							</span>{" "}
							vs last wk
						</p>
					)}
				</div>
			</div>

			{currentStreak > 0 && (
				<div className="flex items-center justify-center gap-1.5 rounded-full bg-secondary px-3 py-1.5">
					<Flame className="w-3.5 h-3.5 text-accent-ink" />
					<span className="text-xs text-foreground">
						<span className="font-bold font-mono">{currentStreak}</span>
						-day streak
					</span>
					{longestStreak > currentStreak && (
						<span className="text-[10px] text-muted-foreground ml-1">Best: {longestStreak}</span>
					)}
				</div>
			)}
		</div>
	);
}
