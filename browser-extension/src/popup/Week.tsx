import { useState } from "react";
import { dayOf, duration, minutesBetween, weekOf } from "../lib/time.ts";
import type { Project, View } from "../tracker/types.ts";
import { type Act, Dot, Heading, minutesOn, Total } from "./Popup.tsx";
import { Sessions } from "./Sessions.tsx";

interface Props {
	view: View;
	projects: Map<string, Project>;
	now: number;
	act: Act;
	busy: boolean;
}

/** Noon, so that no change of the clocks moves it off its day. */
const noon = (day: string) => new Date(`${day}T12:00`);

/** The week's seven days. With the sessions behind them, which only time kept in
 * this browser has here, last week stands beside it, each project has its hours,
 * and a day opens. */
export function Week({ view, projects, now, act, busy }: Props) {
	const { sessions } = view;
	const [back, setBack] = useState(0);
	const [open, setOpen] = useState<string | null>(null);

	const on = (day: string) =>
		(view.days[day] ?? 0) + minutesOn(view, (at) => dayOf(at) === day, now);
	const total = (days: string[]) => days.reduce((sum, day) => sum + on(day), 0);
	const week = weekOf(now, back);
	const opened =
		open && week.includes(open) ? sessions?.filter((s) => dayOf(s.start) === open) : [];

	return (
		<section className="panel" aria-label={sessions ? "Weeks" : "This week"}>
			{sessions ? (
				<div className="weeks">
					{["This week", "Last week"].map((name, i) => (
						<button
							key={name}
							type="button"
							aria-pressed={back === i}
							onClick={() => {
								setBack(i);
								setOpen(null);
							}}
						>
							{name} <Total minutes={total(weekOf(now, i))} />
						</button>
					))}
				</div>
			) : (
				<Heading title="This week">
					<Total minutes={total(week)} />
				</Heading>
			)}
			<Bars
				days={week.map((day) => ({ day, minutes: on(day) }))}
				today={dayOf(now)}
				open={open}
				opens={(day) => sessions?.some((s) => dayOf(s.start) === day) ?? false}
				onOpen={sessions && ((day) => setOpen(day === open ? null : day))}
			/>
			{opened?.length ? (
				<>
					<p className="opened soft">
						{noon(open ?? "").toLocaleDateString([], {
							weekday: "long",
							day: "numeric",
							month: "long",
						})}
					</p>
					<Sessions sessions={opened} projects={projects} correct act={act} busy={busy} />
				</>
			) : (
				sessions && <PerProject view={view} projects={projects} days={week} now={now} />
			)}
		</section>
	);
}

interface BarsProps {
	days: { day: string; minutes: number }[];
	today: string;
	open: string | null;
	opens: (day: string) => boolean;
	/** Absent where a day has nothing to open. */
	onOpen: ((day: string) => void) | undefined;
}

function Bars({ days, today, open, opens, onOpen }: BarsProps) {
	// An hour at least fills the chart, so the first minutes are not a full bar.
	const most = Math.max(60, ...days.map((d) => d.minutes));
	return (
		<ol className="week">
			{days.map(({ day, minutes }) => {
				const said = `${noon(day).toLocaleDateString([], { weekday: "long" })}: ${duration(minutes)}`;
				const drawn = (
					<>
						<span className="bar">
							<span style={{ height: `${(minutes / most) * 100}%` }} />
						</span>
						<small aria-hidden="true">
							{noon(day).toLocaleDateString([], { weekday: "narrow" })}
						</small>
						<span className="unseen">{said}</span>
					</>
				);
				return (
					<li key={day} className={day === today ? "today" : undefined} title={said}>
						{onOpen ? (
							<button
								type="button"
								disabled={!opens(day)}
								aria-expanded={day === open}
								onClick={() => onOpen(day)}
							>
								{drawn}
							</button>
						) : (
							drawn
						)}
					</li>
				);
			})}
		</ol>
	);
}

interface PerProjectProps {
	view: View;
	projects: Map<string, Project>;
	days: string[];
	now: number;
}

function PerProject({ view, projects, days, now }: PerProjectProps) {
	const { sessions = [], running } = view;
	const spans = running ? [...sessions, { ...running, end: now }] : sessions;
	const minutes = new Map<string, number>();
	for (const s of spans) {
		if (!days.includes(dayOf(s.start))) continue;
		minutes.set(s.projectId, (minutes.get(s.projectId) ?? 0) + minutesBetween(s.start, s.end));
	}
	if (minutes.size === 0) return null;
	return (
		<ul className="rows" aria-label="Hours per project">
			{[...minutes]
				.toSorted((a, b) => b[1] - a[1])
				.map(([id, spent]) => (
					<li key={id} className="row slim">
						<Dot color={projects.get(id)?.color} />
						<span className="grow truncate">{projects.get(id)?.name ?? "A project"}</span>
						<Total minutes={spent} />
					</li>
				))}
		</ul>
	);
}
