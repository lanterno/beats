/**
 * AbsenceRequestsSection — the days off waiting on the caller's decision.
 * The note is addressed to the decider and never enters the record, which
 * the lead says. Either decision may carry a comment back; the API's own
 * words surface inside the dialog when a decision is refused (409
 * PERIOD_APPROVED while the month is locked). The names are the row's own:
 * a manager may not list the organisation's projects. Days asked for together
 * are one row and one decision (`requestRuns`).
 */

import { CalendarClock, ChevronDown } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { ABSENCE_TYPE_LABELS } from "@/entities/absence";
import type { RequestRun } from "@/entities/organisation";
import {
	requestRuns,
	runDates,
	useAbsenceRequests,
	useDecideAbsenceRequest,
} from "@/entities/organisation";
import { describeError } from "@/shared/api";
import { formatDate } from "@/shared/lib";
import { Button, Chip } from "@/shared/ui";
import { CommentDialog } from "./CommentDialog";
import { memberLabel, projectLabel } from "./labels";
import { QueryBody, Section } from "./Section";
import { LEAD, LIST } from "./styles";

/** "Nadia · Backend · Nov 3, 2026, vacation (half day)". */
function asked(run: RequestRun): string {
	const request = run.first;
	const kind = (ABSENCE_TYPE_LABELS[request.type] ?? request.type).toLowerCase();
	return `${memberLabel(request.memberName)} · ${projectLabel(request.projectName)} · ${runDates(run)}, ${kind}${request.halfDay ? " (half day)" : ""}`;
}

export function AbsenceRequestsSection({ organisationId }: { organisationId: string }) {
	const requests = useAbsenceRequests(organisationId, { pending: true });
	const decide = useDecideAbsenceRequest(organisationId);
	const [open, setOpen] = useState<{ run: RequestRun; approve: boolean } | null>(null);
	// The decided ones, read only once asked for — a decider checking what
	// was already answered, or who answered it.
	const [showDecided, setShowDecided] = useState(false);
	const everything = useAbsenceRequests(organisationId, { enabled: showDecided });
	const decided = requestRuns((everything.data ?? []).filter((r) => r.status !== "pending")).slice(
		0,
		20,
	);

	const decideNow = async ({ requests: days }: RequestRun, approve: boolean, comment: string) => {
		// After a refusal midway, only the days still waiting are sent again.
		const waiting = new Set(requests.data?.map((r) => r.id));
		await decide.mutateAsync({
			requestIds: days.map((r) => r.id).filter((id) => waiting.has(id)),
			approve,
			comment: comment || undefined,
		});
		setOpen(null);
		const many = days.length > 1;
		if (approve) toast.success(many ? "Days off approved" : "Day off approved");
		else toast.success(many ? "Requests declined" : "Request declined");
	};

	return (
		<Section
			label="Absence requests"
			icon={CalendarClock}
			lead="The note is addressed to you — the record never shows it."
		>
			<QueryBody
				query={requests}
				errorText="The requests could not be read."
				empty="Nothing waiting."
			>
				{(rows) => (
					<ul className={LIST}>
						{requestRuns(rows).map((run) => {
							const request = run.first;
							return (
								<li key={request.id} className="py-2.5 text-[12.5px] space-y-1">
									<div className="flex items-center gap-2 flex-wrap">
										<span className="font-bold text-foreground">
											{memberLabel(request.memberName)}
										</span>
										<span className="text-muted-foreground">
											{projectLabel(request.projectName)} · {runDates(run)} ·{" "}
											{(ABSENCE_TYPE_LABELS[request.type] ?? request.type).toLowerCase()}
											{request.halfDay && " · half day"} · asked {formatDate(request.requestedAt)}
										</span>
										<span className="ml-auto flex items-center gap-2">
											<Button
												type="button"
												size="sm"
												className="h-7 px-2.5 text-xs"
												onClick={() => setOpen({ run, approve: true })}
												disabled={decide.isPending}
												aria-label={`Approve ${asked(run)}`}
											>
												Approve
											</Button>
											<Button
												type="button"
												variant="secondary"
												size="sm"
												className="h-7 px-2.5 text-xs hover:text-destructive-ink"
												onClick={() => setOpen({ run, approve: false })}
												disabled={decide.isPending}
												aria-label={`Decline ${asked(run)}`}
											>
												Decline
											</Button>
										</span>
									</div>
									{request.note && <p className="text-muted-foreground">“{request.note}”</p>}
								</li>
							);
						})}
					</ul>
				)}
			</QueryBody>
			<div className="py-2">
				<button
					type="button"
					onClick={() => setShowDecided((o) => !o)}
					aria-expanded={showDecided}
					className="flex items-center gap-1.5 text-[12.5px] font-bold text-foreground focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring rounded-full"
				>
					<ChevronDown
						className={`w-3.5 h-3.5 text-muted-foreground transition-transform ${showDecided ? "" : "-rotate-90"}`}
						aria-hidden="true"
					/>
					{showDecided ? "Hide the decided ones" : "Recently decided"}
				</button>
				{showDecided &&
					(everything.error ? (
						<p className={`${LEAD} py-2`} role="alert">
							{describeError(everything.error, "The decided requests could not be read.")}
						</p>
					) : !everything.data ? (
						<p className={`${LEAD} py-2`}>Loading…</p>
					) : decided.length === 0 ? (
						<p className={`${LEAD} py-2`}>Nothing decided yet.</p>
					) : (
						<ul className={`${LIST} mt-1`}>
							{decided.map((run) => {
								const request = run.first;
								return (
									<li key={request.id} className="py-2 text-[12.5px] space-y-0.5">
										<div className="flex items-center gap-2 flex-wrap">
											<span className="text-muted-foreground">{asked(run)}</span>
											<Chip tone={request.status === "approved" ? "ok" : "bad"}>
												{request.status}
											</Chip>
											{request.decidedByName && (
												<span className="text-muted-foreground">by {request.decidedByName}</span>
											)}
										</div>
										{request.comment && (
											<p className="text-muted-foreground">“{request.comment}”</p>
										)}
									</li>
								);
							})}
						</ul>
					))}
			</div>
			{open && (
				<CommentDialog
					key={`${open.run.first.id}-${open.approve}`}
					title={
						open.approve
							? `Approve ${open.run.requests.length > 1 ? "these days" : "this day"} off?`
							: `Decline ${open.run.requests.length > 1 ? "these days" : "this day"} off?`
					}
					context={asked(open.run)}
					hint={open.run.first.note ? <p className={LEAD}>“{open.run.first.note}”</p> : undefined}
					commentLabel={open.approve ? "Comment (optional)" : "Comment (recommended)"}
					confirmLabel={open.approve ? "Approve" : "Decline"}
					busyLabel="Sending…"
					danger={!open.approve}
					onClose={() => setOpen(null)}
					onSend={(comment) => decideNow(open.run, open.approve, comment)}
				/>
			)}
		</Section>
	);
}
