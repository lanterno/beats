import { dayOf, duration, weekOf } from "../lib/time.ts";
import type { View } from "../tracker/types.ts";
import { Heading, minutesOn, Total } from "./Popup.tsx";

export function Week({ view, now }: { view: View; now: number }) {
	const today = dayOf(now);
	const days = weekOf(now).map((day) => ({
		day,
		minutes: (view.days[day] ?? 0) + minutesOn(view, (at) => dayOf(at) === day, now),
	}));
	// An hour at least fills the chart, so the first minutes are not a full bar.
	const most = Math.max(60, ...days.map((d) => d.minutes));
	return (
		<section className="panel" aria-label="This week">
			<Heading title="This week">
				<Total minutes={days.reduce((sum, d) => sum + d.minutes, 0)} />
			</Heading>
			<ol className="week">
				{days.map(({ day, minutes }) => {
					// Noon, so that no change of the clocks moves it off its day.
					const date = new Date(`${day}T12:00`);
					const name = date.toLocaleDateString([], { weekday: "long" });
					return (
						<li
							key={day}
							className={day === today ? "today" : undefined}
							title={`${name}: ${duration(minutes)}`}
						>
							<span className="bar">
								<span style={{ height: `${(minutes / most) * 100}%` }} />
							</span>
							<small aria-hidden="true">{date.toLocaleDateString([], { weekday: "narrow" })}</small>
							<span className="unseen">
								{name}: {duration(minutes)}
							</span>
						</li>
					);
				})}
			</ol>
		</section>
	);
}
