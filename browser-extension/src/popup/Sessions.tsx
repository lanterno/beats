import { useState } from "react";
import { duration, minutesBetween, timeFrom, timeOfDay } from "../lib/time.ts";
import type { Project, Session } from "../tracker/types.ts";
import { Icon } from "../ui/icons.tsx";
import { EndedAt } from "./EndedAt.tsx";
import { type Act, Dot } from "./Popup.tsx";

interface Shared {
	/** Whether a session can be ended earlier here, or only deleted. */
	correct: boolean;
	act: Act;
	busy: boolean;
}

interface Props extends Shared {
	sessions: Session[];
	projects: Map<string, Project>;
}

export function Sessions({ sessions, projects, ...shared }: Props) {
	if (sessions.length === 0) return null;
	return (
		<ul className="rows">
			{sessions.map((s) => (
				<SessionRow key={s.id} session={s} project={projects.get(s.projectId)} {...shared} />
			))}
		</ul>
	);
}

interface RowProps extends Shared {
	session: Session;
	project: Project | undefined;
}

function SessionRow({ session, project, correct, act, busy }: RowProps) {
	const [open, setOpen] = useState<"changing" | "deleting" | null>(null);
	const { id, start, end } = session;
	const name = project?.name ?? "A project";
	const span = `${timeOfDay(start)} to ${timeFrom(start, end)}`;
	if (open === "deleting") {
		return (
			<li className="row">
				<span className="grow">Delete this session?</span>
				<button
					type="button"
					className="link danger"
					disabled={busy}
					onClick={() => act({ type: "delete-session", id })}
				>
					Delete
				</button>
				<button type="button" className="link" onClick={() => setOpen(null)}>
					Keep
				</button>
			</li>
		);
	}
	return (
		<li>
			<div className="row">
				<Dot color={project?.color} />
				<span className="grow two">
					<span className="truncate">{name}</span>
					<small className="soft">{span}</small>
				</span>
				<span className="figures">{duration(minutesBetween(start, end))}</span>
				<button
					type="button"
					className="round"
					aria-label={`${correct ? "Change" : "Delete"} ${name}, ${span}`}
					aria-expanded={correct ? open === "changing" : undefined}
					onClick={() => setOpen(correct ? (open ? null : "changing") : "deleting")}
				>
					<Icon name={correct ? "edit" : "close"} size={13} />
				</button>
			</div>
			{open === "changing" && (
				<EndedAt
					start={start}
					end={end}
					busy={busy}
					onSave={async (at) => {
						if (await act({ type: "end-session", id, end: at })) setOpen(null);
					}}
				>
					<button type="button" className="link danger" onClick={() => setOpen("deleting")}>
						Delete
					</button>
					<button type="button" className="link" onClick={() => setOpen(null)}>
						Cancel
					</button>
				</EndedAt>
			)}
		</li>
	);
}
