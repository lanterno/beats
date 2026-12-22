import { useState } from "react";
import { dayOf, duration, minutesBetween, timeOfDay } from "../lib/time.ts";
import type { Project, Session, View } from "../tracker/types.ts";
import { Icon } from "../ui/icons.tsx";
import { type Act, Dot, Heading, minutesOn, Total } from "./Popup.tsx";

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
			{sessions.length > 0 && (
				<ul className="rows">
					{sessions.map((s) => (
						<SessionRow
							key={s.id}
							session={s}
							project={projects.get(s.projectId)}
							act={act}
							busy={busy}
						/>
					))}
				</ul>
			)}
		</section>
	);
}

interface RowProps {
	session: Session;
	project: Project | undefined;
	act: Act;
	busy: boolean;
}

function SessionRow({ session, project, act, busy }: RowProps) {
	const [asking, setAsking] = useState(false);
	const span = `${timeOfDay(session.start)} to ${timeOfDay(session.end)}`;
	if (asking) {
		return (
			<li className="row">
				<span className="grow">Delete this session?</span>
				<button
					type="button"
					className="link danger"
					disabled={busy}
					onClick={() => act({ type: "delete-session", id: session.id })}
				>
					Delete
				</button>
				<button type="button" className="link" onClick={() => setAsking(false)}>
					Keep
				</button>
			</li>
		);
	}
	return (
		<li className="row">
			<Dot color={project?.color} />
			<span className="grow two">
				<span className="truncate">{project?.name ?? "A project"}</span>
				<small className="soft">{span}</small>
			</span>
			<span className="figures">{duration(minutesBetween(session.start, session.end))}</span>
			<button
				type="button"
				className="round"
				aria-label={`Delete ${project?.name ?? "session"}, ${span}`}
				onClick={() => setAsking(true)}
			>
				<Icon name="close" size={13} />
			</button>
		</li>
	);
}
