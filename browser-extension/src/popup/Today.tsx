import { dayOf, minutesBetween } from "../lib/time.ts";
import type { Project, View } from "../tracker/types.ts";
import { type Act, Heading, minutesOn, Total } from "./Popup.tsx";
import { Sessions } from "./Sessions.tsx";

interface Props {
	view: View;
	projects: Map<string, Project>;
	now: number;
	act: Act;
	busy: boolean;
}

export function Today({ view, projects, now, act, busy }: Props) {
	const today = dayOf(now);
	const isToday = (at: number) => dayOf(at) === today;
	// The view may be from before midnight, when it was somebody's last look.
	const sessions = view.today.filter((s) => isToday(s.start));
	const minutes =
		sessions.reduce((sum, s) => sum + minutesBetween(s.start, s.end), 0) +
		minutesOn(view, isToday, now);
	return (
		<section className="panel" aria-label="Today">
			<Heading title="Today">
				<Total minutes={minutes} />
			</Heading>
			<Sessions
				sessions={sessions}
				projects={projects}
				correct={view.mode === "local"}
				act={act}
				busy={busy}
			/>
		</section>
	);
}
