/**
 * OrganisationPanel — the rail's Organisation (docs/organisations.md). On
 * an organisation's project: whose it is, which hours on it they read, and
 * where to see what they see. On a personal project of a
 * member: the offer to connect it, from a day they choose — a dialog of
 * its own on the page, not a step buried in the settings drawer. Nothing
 * for a person in no organisation, or on a project billed to a client,
 * which stays personal.
 */

import { Building2 } from "lucide-react";
import { useId, useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";
import type { Timesheet, TimesheetStatus } from "@/entities/organisation";
import {
	ConnectProjectDialog,
	describeHoursSeen,
	endedMonths,
	OrganisationMark,
	organisationToday,
	sheetMonthTitle,
	useMemberships,
	useSubmitTimesheet,
	useTimesheets,
} from "@/entities/organisation";
import {
	balanceIsFinal,
	type CountedBy,
	describeCountedBy,
	firstRecordedAt,
	type ProjectWithDuration,
	reachesFrom,
	useProjects,
	workSince,
} from "@/entities/project";
import { useAllBeats } from "@/entities/session";
import { describeError } from "@/shared/api";
import { hoursText, laterIso, parseUtcIso } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { LABEL, LINKISH, SELECT_PILL } from "./styles";

export interface OrganisationPanelProps {
	project: ProjectWithDuration;
	todayIso: string;
	/** Billed to a client: the API refuses to connect it, so nothing is offered. */
	billed?: boolean;
}

/** "approved · 42.5 h" with what approval froze, else the status in words. */
function sheetWords(sheet: Timesheet): string {
	const words: Record<TimesheetStatus, string> = {
		submitted: "submitted",
		approved: "approved",
		changes_requested: "changes requested",
		reopened: "reopened",
	};
	if (sheet.status === "approved" && sheet.frozen) {
		return `approved · ${hoursText(sheet.frozen.worked)}`;
	}
	return words[sheet.status];
}

/**
 * My timesheets on this project, picked out by `userId`, since a decider or a
 * viewer is answered with everyone's, and a submit for an ended month without
 * a submitted or approved sheet.
 */
function TimesheetsBlock({
	organisationId,
	projectId,
	userId,
	timezone,
	since,
	countedBy,
}: {
	organisationId: string;
	projectId: string;
	/** The caller's own, off their membership. */
	userId: string;
	/** The organisation's: it decides when a month has ended. */
	timezone: string;
	since?: string;
	/** The contract on another project that counts these hours too. */
	countedBy?: CountedBy;
}) {
	const id = useId();
	const { data: timesheets } = useTimesheets(organisationId);
	const submit = useSubmitTimesheet(organisationId);
	const mine = (timesheets ?? [])
		.filter((t) => t.projectId === projectId && t.userId === userId)
		.sort((a, b) => b.month.localeCompare(a.month));
	const settled = new Set(
		mine.filter((t) => t.status === "submitted" || t.status === "approved").map((t) => t.month),
	);
	const open = endedMonths(organisationToday(timezone), 6, since).filter((m) => !settled.has(m));
	const [month, setMonth] = useState("");
	const chosen = open.includes(month) ? month : (open[0] ?? "");

	return (
		<div className="mt-3 pt-2.5 border-t border-border">
			<h4 className={LABEL}>Timesheets</h4>
			<p className="mt-1 text-xs text-muted-foreground font-medium leading-normal">
				Approval freezes the month and locks its days; a decider can reopen it.
				{countedBy && ` ${describeCountedBy(countedBy)}`}
				{countedBy?.assigned && " Submit its month as well."}
			</p>
			{mine.length > 0 && (
				<ul className="mt-1.5 flex flex-col" aria-label="Timesheets">
					{mine.map((sheet) => (
						<li
							key={sheet.id}
							className="py-[5px] border-t border-border first:border-t-0 text-[12.5px] font-medium text-foreground"
						>
							{sheetMonthTitle(sheet.month)} — {sheetWords(sheet)}
							{sheet.comment && (
								<small className="block text-muted-foreground text-[11.5px] font-medium">
									“{sheet.comment}”
								</small>
							)}
						</li>
					))}
				</ul>
			)}
			{open.length === 0 && mine.length === 0 && (
				<p className="mt-1.5 text-[12.5px] font-medium text-foreground">No month to submit yet.</p>
			)}
			{open.length > 0 && (
				<div className="mt-2 flex items-center gap-2">
					<label htmlFor={`${id}-month`} className="sr-only">
						Month to submit
					</label>
					<select
						id={`${id}-month`}
						value={chosen}
						onChange={(e) => setMonth(e.target.value)}
						className={SELECT_PILL}
					>
						{open.map((m) => (
							<option key={m} value={m}>
								{sheetMonthTitle(m)}
							</option>
						))}
					</select>
					<Button
						type="button"
						variant="secondary"
						size="sm"
						disabled={submit.isPending || !chosen}
						onClick={() =>
							submit.mutate(
								{ projectId, month: chosen },
								{
									onSuccess: () => toast.success("Timesheet submitted"),
									onError: (err) =>
										toast.error(describeError(err, "Failed to submit the timesheet")),
								},
							)
						}
					>
						Submit
					</Button>
				</div>
			)}
		</div>
	);
}

export function OrganisationPanel({ project, todayIso, billed = false }: OrganisationPanelProps) {
	const { data: memberships } = useMemberships();
	const beats = useAllBeats().data;
	const { data: projects } = useProjects();
	const [connecting, setConnecting] = useState(false);
	const active = (memberships ?? []).filter((m) => m.leftAt === undefined);
	const organisation = project.organisation;

	/** Which contract would count this project's hours, were it connected there and shared from that day. */
	const countedNote = (organisationId: string, sharedFrom: string) => {
		const holder = projects?.find(
			(p) =>
				p.organisation?.id === organisationId &&
				p.contract &&
				!balanceIsFinal(p.contract, todayIso) &&
				reachesFrom(p),
		);
		const reaches = holder && reachesFrom(holder);
		if (project.contract || !reaches) return undefined;
		const fromDay = laterIso(reaches, sharedFrom);
		return describeCountedBy({ projectId: holder.id, name: holder.name, fromDay, assigned: true });
	};

	if (organisation) {
		const me = active.find((m) => m.organisation.id === organisation.id);
		const kept = organisation.privateBeforeAt;
		const first = firstRecordedAt(project, beats ?? []);
		const earlierToo =
			beats && kept ? !!first && parseUtcIso(first) < parseUtcIso(kept) : undefined;
		return (
			<Panel role="region" aria-label="Organisation" padding="px-6 py-5">
				<p className={LABEL}>Organisation</p>
				<div className="mt-2 flex items-center gap-2">
					<OrganisationMark name={organisation.name} logoUrl={organisation.logoUrl} size="md" />
				</div>
				<p className="mt-1.5 text-[12.5px] font-medium text-muted-foreground leading-normal">
					{organisation.name} owns this project and sees{" "}
					{describeHoursSeen(organisation, earlierToo)}.{" "}
					{organisation.contractManaged
						? `Your goal and local repo paths stay yours; ${organisation.name} manages the contract and your days off.`
						: organisation.countedBy && !project.contract
							? "Your goal and local repo paths stay yours."
							: "Your goal, local repo paths and contract stay yours."}
				</p>
				<div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1">
					<Link to={`/organisations/${organisation.id}/visible`} className={LINKISH}>
						What {organisation.name} can see
					</Link>
					<Link to={`/organisations/${organisation.id}`} className={LINKISH}>
						Open {organisation.name}
					</Link>
				</div>
				{me && (
					<TimesheetsBlock
						organisationId={organisation.id}
						projectId={project.id}
						userId={me.userId}
						timezone={me.organisation.timezone}
						since={workSince(project, beats ?? [], me.organisation.timezone)}
						countedBy={organisation.countedBy}
					/>
				)}
			</Panel>
		);
	}

	if (active.length === 0 || billed || project.archived) return null;

	const only = active.length === 1 ? active[0].organisation.name : null;
	return (
		<Panel role="region" aria-label="Organisation" padding="px-6 py-5">
			<p className={LABEL}>Organisation</p>
			<p className="mt-2 text-[12.5px] font-medium text-muted-foreground leading-normal">
				Yours alone. Connecting it makes its hours part of an organisation's working-time record,
				from a day you choose.
			</p>
			<Button
				type="button"
				variant="secondary"
				size="sm"
				className="mt-3 h-auto min-h-8 max-w-full whitespace-normal py-1.5 text-left"
				onClick={() => setConnecting(true)}
			>
				<Building2 aria-hidden="true" />
				{only ? `Connect to ${only}…` : "Connect to an organisation…"}
			</Button>
			{connecting && (
				<ConnectProjectDialog
					project={{ id: project.id, name: project.name }}
					memberships={active}
					todayIso={todayIso}
					countedNote={countedNote}
					onConnected={() => setConnecting(false)}
					onClose={() => setConnecting(false)}
				/>
			)}
		</Panel>
	);
}
