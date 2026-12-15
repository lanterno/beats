/**
 * The change a request asks for, as it would be written: the same figures, in
 * the same formats, as the pages it will show on.
 */
import type { ReactNode } from "react";
import { ABSENCE_TYPE_LABELS, type AbsenceType } from "@/entities/absence";
import {
	type AssistantRequest,
	type DaysOffAsked,
	dayOf,
	daysOffText,
	lengthText,
	type PlanAsked,
	type SessionAsked,
	spanText,
} from "@/entities/assistant-request";
import { OrganisationMark } from "@/entities/organisation";
import type { Project } from "@/entities/project";
import {
	addIsoDays,
	formatShortDate,
	hoursText,
	longDate,
	mondayOfIso,
	todayIso,
} from "@/shared/lib";
import { LABEL, LEAD } from "./styles";

export type ProjectNames = ReadonlyMap<string, Pick<Project, "name" | "color" | "organisation">>;

type State = AssistantRequest["state"];

export function ChangeDetails({
	request: { change, state },
	projects,
}: {
	request: AssistantRequest;
	projects: ProjectNames;
}) {
	switch (change.kind) {
		case "session":
			return <SessionDetails change={change} state={state} projects={projects} />;
		case "days-off":
			return <DaysOffDetails change={change} projects={projects} />;
		case "plan":
			return <PlanDetails change={change} state={state} projects={projects} />;
		case "unknown":
			return null;
	}
}

function SessionDetails({
	change: { projectIds, start, end, overlaps },
	state,
	projects,
}: {
	change: SessionAsked;
	state: State;
	projects: ProjectNames;
}) {
	const day = dayOf(start);
	return (
		<>
			<Facts>
				<Fact label="Project">
					<ProjectName id={projectIds[0]} projects={projects} />
				</Fact>
				<Fact label="Day">{longDate(day)}</Fact>
				<Fact label="Time">{spanText(day, start, end)}</Fact>
				<Fact label="Length">{lengthText(start, end)}</Fact>
			</Facts>
			{state === "pending" && overlaps.length > 0 && (
				<section
					aria-label="Sessions at that time"
					className="rounded-2xl bg-accent/15 px-4 py-3 space-y-1.5"
				>
					<p className="text-[13px] font-bold text-foreground">
						{overlaps.length === 1
							? "You already have a session at that time"
							: `You already have ${overlaps.length} sessions at that time`}
					</p>
					<ul className="space-y-1">
						{overlaps.map((o) => (
							<li
								key={o.id}
								className="flex flex-wrap items-center gap-x-3 text-[12.5px] font-medium text-foreground"
							>
								<ProjectName id={o.projectId} projects={projects} />
								<span className="font-mono font-bold">{spanText(day, o.start, o.end)}</span>
							</li>
						))}
					</ul>
					<p className="text-[12.5px] text-foreground">
						If you approve, both stay and the time they share counts twice.
					</p>
				</section>
			)}
		</>
	);
}

function DaysOffDetails({ change, projects }: { change: DaysOffAsked; projects: ProjectNames }) {
	const { projectIds, days, type, someLeftOut } = change;
	return (
		<Facts>
			<Fact label="Project">
				<ProjectName id={projectIds[0]} projects={projects} />
			</Fact>
			<Fact label="What">
				{ABSENCE_TYPE_LABELS[type as AbsenceType] ?? type}, {daysOffText(change)}
			</Fact>
			<Fact label={days.length === 1 ? "Day" : "Days"}>
				{days.length === 1 ? (
					longDate(days[0])
				) : (
					<>
						{longDate(days[0])} – {longDate(days[days.length - 1])}
						<ul
							aria-label="Each day"
							className="mt-1.5 flex flex-wrap gap-1.5 max-h-40 overflow-y-auto"
						>
							{days.map((day) => (
								<li key={day} className="rounded-full bg-secondary px-2.5 py-0.5 text-xs">
									{formatShortDate(day)}
								</li>
							))}
						</ul>
					</>
				)}
				{someLeftOut && (
					<p className={`${LEAD} mt-1.5 font-normal`}>
						Weekends and the contract's holidays are left out.
					</p>
				)}
			</Fact>
		</Facts>
	);
}

function PlanDetails({
	change: { weekOf, targets },
	state,
	projects,
}: {
	change: PlanAsked;
	state: State;
	projects: ProjectNames;
}) {
	const thisWeek = weekOf === mondayOfIso(todayIso());
	// What the plan says now is the target itself once that is approved.
	const showNow = state !== "approved";
	return (
		<>
			<Facts>
				<Fact label="Week">
					{longDate(weekOf)} – {longDate(addIsoDays(weekOf, 6))}
					{thisWeek && " (this week)"}
				</Fact>
			</Facts>
			<table className="w-full text-[13px] font-medium text-foreground">
				<thead>
					<tr>
						<th scope="col" className={`${LABEL} text-left pb-1`}>
							Project
						</th>
						{showNow && (
							<th scope="col" className={`${LABEL} text-right pb-1 pl-3 whitespace-nowrap`}>
								Now
							</th>
						)}
						<th scope="col" className={`${LABEL} text-right pb-1 pl-3 whitespace-nowrap`}>
							{state === "pending" ? "After" : state === "approved" ? "Target" : "Asked for"}
						</th>
					</tr>
				</thead>
				<tbody>
					{targets.map((t) => (
						<tr key={t.projectId} className="border-t border-border">
							<th scope="row" className="py-2 text-left font-medium">
								<ProjectName id={t.projectId} projects={projects} />
							</th>
							{showNow && (
								<td className="py-2 pl-3 text-right whitespace-nowrap font-mono font-bold text-muted-foreground">
									{t.hoursNow === undefined ? "none" : hoursText(t.hoursNow)}
								</td>
							)}
							<td className="py-2 pl-3 text-right whitespace-nowrap font-mono font-bold">
								{hoursText(t.hours)}
							</td>
						</tr>
					))}
				</tbody>
			</table>
			{state === "pending" && (
				<p className={LEAD}>Every other target in that week stays as it is.</p>
			)}
		</>
	);
}

function Facts({ children }: { children: ReactNode }) {
	return (
		<dl className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-3 gap-y-2 items-baseline text-[13.5px] font-bold text-foreground">
			{children}
		</dl>
	);
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
	return (
		<>
			<dt className={LABEL}>{label}</dt>
			<dd className="min-w-0">{children}</dd>
		</>
	);
}

/** The project as every list has it, but for a long name, which wraps: what is approved is never cut short. */
function ProjectName({ id, projects }: { id: string; projects: ProjectNames }) {
	const project = projects.get(id);
	return (
		<span className="inline-flex max-w-full items-baseline gap-2">
			<span
				className="w-2 h-2 rounded-full shrink-0 self-start mt-[0.4em] bg-muted-foreground"
				style={project && { backgroundColor: project.color }}
				aria-hidden
			/>
			<span className="wrap-anywhere">{project?.name ?? "A project that is gone"}</span>
			{project?.organisation && (
				<OrganisationMark
					name={project.organisation.name}
					logoUrl={project.organisation.logoUrl}
					className="shrink-0 max-w-32"
				/>
			)}
		</span>
	);
}
