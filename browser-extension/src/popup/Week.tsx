import { useState } from "react";
import { dayOf, duration, minutesBetween, weekOf } from "../lib/time.ts";
import { minutesPerDay } from "../tracker/local.ts";
import type { Project, View } from "../tracker/types.ts";
import { type Act, Dot, minutesOn, Total } from "./Popup.tsx";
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

/** The week's seven days, with last week beside it: each project has its hours, and a
 * day opens to its sessions. */
export function Week({ view, projects, now, act, busy }: Props) {
	const { sessions } = view;
	const [back, setBack] = useState(0);
	const [open, setOpen] = useState<string | null>(null);

	const finished = minutesPerDay(sessions);
	const on = (day: string) =>
		(finished[day] ?? 0) + minutesOn(view, (at) => dayOf(at) === day, now);
	const total = (days: string[]) => days.reduce((sum, day) => sum + on(day), 0);
	const week = weekOf(now, back);
	const opened = open && week.includes(open) ? sessions.filter((s) => dayOf(s.start) === open) : [];

	return (
		<section className="panel" aria-label="Weeks">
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
						<span>{name}</span> <Total minutes={total(weekOf(now, i))} />
					</button>
				))}
			</div>
			<Bars
				days={week.map((day) => ({ day, minutes: on(day) }))}
				today={dayOf(now)}
				open={open}
				opens={(day) => sessions.some((s) => dayOf(s.start) === day)}
				onOpen={(day) => setOpen(day === open ? null : day)}
			/>
			{opened.length > 0 ? (
				<>
					<p className="opened soft">
						{noon(open ?? "").toLocaleDateString([], {
							weekday: "long",
							day: "numeric",
							month: "long",
						})}
					</p>
					<Sessions sessions={opened} projects={projects} act={act} busy={busy} />
				</>
			) : (
				<PerProject view={view} projects={projects} days={week} now={now} />
			)}
		</section>
	);
}

interface BarsProps {
	days: { day: string; minutes: number }[];
	today: string;
	open: string | null;
	opens: (day: string) => boolean;
	onOpen: (day: string) => void;
}

function Bars({ days, today, open, opens, onOpen }: BarsProps) {
	// An hour at least fills the chart, so the first minutes are not a full bar.
	const most = Math.max(60, ...days.map((d) => d.minutes));
	return (
		<ol className="week">
			{days.map(({ day, minutes }) => {
				const said = `${noon(day).toLocaleDateString([], { weekday: "long" })}: ${duration(minutes)}`;
				return (
					<li key={day} className={day === today ? "today" : undefined} title={said}>
						<button
							type="button"
							disabled={!opens(day)}
							aria-expanded={day === open}
							onClick={() => onOpen(day)}
						>
							<span className="bar">
								<span style={{ height: `${(minutes / most) * 100}%` }} />
							</span>
							<small aria-hidden="true">
								{noon(day).toLocaleDateString([], { weekday: "narrow" })}
							</small>
							<span className="unseen">{said}</span>
						</button>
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
	const { sessions, running } = view;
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
