import { useState } from "react";
import { dayOf, duration, minutesBetween } from "../lib/time.ts";
import { NAME_LENGTH } from "../tracker/local.ts";
import type { Project, View } from "../tracker/types.ts";
import { Icon } from "../ui/icons.tsx";
import { NewProject } from "./NewProject.tsx";
import { type Act, Dot, Heading } from "./Popup.tsx";

interface Props {
	view: View;
	act: Act;
	busy: boolean;
}

export function Projects({ view, act, busy }: Props) {
	const [adding, setAdding] = useState(false);
	const [editing, setEditing] = useState(false);
	const offered = view.offered.flatMap((id) => view.projects.find((p) => p.id === id) ?? []);

	return (
		<section className="panel" aria-label="Projects">
			<Heading title="Projects">
				{/* An account's projects have a page of their own in the web app. */}
				{view.mode === "local" && offered.length > 0 && (
					<button type="button" className="link" onClick={() => setEditing(!editing)}>
						{editing ? "Done" : "Edit"}
					</button>
				)}
			</Heading>
			<ul className="rows">
				{offered.map((project) =>
					editing ? (
						<EditRow key={project.id} project={project} act={act} busy={busy} />
					) : (
						<StartRow key={project.id} project={project} view={view} act={act} busy={busy} />
					),
				)}
			</ul>
			{adding ? (
				<NewProject act={act} busy={busy} start={false} autoFocus onDone={() => setAdding(false)} />
			) : (
				<button type="button" className="link add" onClick={() => setAdding(true)}>
					<Icon name="plus" size={13} /> New project
				</button>
			)}
		</section>
	);
}

function StartRow({ project, view, act, busy }: Props & { project: Project }) {
	const running = view.running?.projectId === project.id;
	const today = dayOf(Date.now());
	const minutes = view.sessions
		.filter((s) => s.projectId === project.id && dayOf(s.start) === today)
		.reduce((sum, s) => sum + minutesBetween(s.start, s.end), 0);
	return (
		<li>
			<button
				type="button"
				className="row"
				aria-current={running || undefined}
				aria-label={running ? `Stop ${project.name}` : `Start ${project.name}`}
				disabled={busy}
				onClick={() => act(running ? { type: "stop" } : { type: "start", projectId: project.id })}
			>
				<Dot color={project.color} />
				<span className="truncate grow">
					{project.name}
					{/* Its hours are read by somebody else, so the row says who. */}
					{project.organisation && <small className="soft"> {project.organisation}</small>}
				</span>
				{minutes >= 0.5 && <span className="figures soft">{duration(minutes)}</span>}
				<span className="go">
					<Icon name={running ? "stop" : "play"} size={12} />
				</span>
			</button>
		</li>
	);
}

function EditRow({ project, act, busy }: Omit<Props, "view"> & { project: Project }) {
	const [name, setName] = useState(project.name);
	const save = async () => {
		if (name.trim() === project.name) return;
		if (!(await act({ type: "rename-project", id: project.id, name }))) setName(project.name);
	};
	return (
		<li className="row">
			<Dot color={project.color} />
			<input
				className="field grow"
				aria-label={`Name of ${project.name}`}
				maxLength={NAME_LENGTH}
				value={name}
				onChange={(e) => setName(e.target.value)}
				onBlur={save}
				onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
			/>
			<button
				type="button"
				className="round"
				aria-label={`Take ${project.name} off the list`}
				title="Take off the list. Its time still counts."
				disabled={busy}
				onClick={() => act({ type: "remove-project", id: project.id })}
			>
				<Icon name="close" size={13} />
			</button>
		</li>
	);
}
