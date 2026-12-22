/**
 * Today: the reason to open the control plane (docs/backoffice.md § The
 * pages). One sentence saying what matters, off the checks and then the queue
 * (shared/lib/today.ts); the next things due; whether the product is up and
 * what customers are told; the jobs waiting out a window; the last few things
 * the back office did; and what the platform costs. Every figure is one of
 * the reads the other pages already make, and Shipped says whether the API's
 * newest revision became ready.
 */

import { type UseQueryResult, useQuery } from "@tanstack/react-query";
import { Fragment } from "react";
import { Link } from "react-router";
import { get } from "@/shared/api/client";
import type {
	CapacityReport,
	DeployStateReport,
	FreezeState,
	PublicStatus,
	QueueRow,
	ReleasesReport,
} from "@/shared/api/schema";
import { useConsole } from "@/shared/lib/console";
import { dollars, formatBytes, minuteOf } from "@/shared/lib/format";
import { LIVE, useHealth } from "@/shared/lib/health";
import { bucketOf, dueLabel, kindOf, needing, waitingOut } from "@/shared/lib/queue";
import { deploySentence, releasesHeadline } from "@/shared/lib/releases";
import { today } from "@/shared/lib/today";
import { useNow } from "@/shared/lib/useNow";
import {
	buttonClass,
	Chip,
	day,
	Empty,
	Facts,
	Id,
	Page,
	Pair,
	Panel,
	Prose,
	Table,
} from "@/shared/ui";
import { Answer } from "@/shared/ui/Answer";
import { HealthPanel } from "@/shared/ui/HealthPanel";

/** How many of the queue's rows Today shows before "Open the queue". */
const NEXT = 4;
/** How many audit rows. */
const RECENT = 5;
/** How often the sentence is worked out again with nothing new read, so that
 * "nothing needs you" does not outlive the answers behind it. */
const TICK = 5_000;

type Row = Record<string, unknown>;

/** The coach's cost since the 1st of this UTC month, from each row's day and cost alone. */
export function monthSpend(
	capacity: {
		coach_cost: ReadonlyArray<Pick<CapacityReport["coach_cost"][number], "day" | "cost_usd">>;
	},
	now: Date,
): number {
	const month = now.toISOString().slice(0, 7);
	return capacity.coach_cost
		.filter((c) => c.day.startsWith(month))
		.reduce((sum, c) => sum + c.cost_usd, 0);
}

/** What customers are being told, in a line. When the state began is not in
 * the file; when it was last posted about is. */
function toldInWords(s: PublicStatus): string {
	if (!s.published)
		return "Nothing has been published yet, so the public page says it could not load the status. Publish once to give it one.";
	const state = `${(s.state ?? "").charAt(0).toUpperCase()}${(s.state ?? "").slice(1)}.`;
	const posted = s.updated_at ? ` Posted ${minuteOf(s.updated_at)} UTC` : "";
	return `${state}${posted}${s.message ? `: “${s.message}”` : posted ? "." : ""}`;
}

/** What customers are being told (docs/status-page.md), and the way to say more. */
function StatusPanel({ status }: { status: UseQueryResult<PublicStatus> }) {
	const known = status.data?.available ? status.data.state : null;
	const quiet = known === null || known === "operational";
	return (
		<Panel raised={!quiet} title="What customers see">
			<Answer of={status}>
				{(s) =>
					!s.available ? (
						<Prose>
							This deployment has no status bucket, so there is no public status page to write to.
						</Prose>
					) : s.state === null ? (
						// No publish is offered: the API refuses one over a file it cannot
						// read, and cannot write one where it cannot reach.
						<div className="flex flex-wrap items-center justify-between gap-4 px-6 pb-5">
							<p className="min-w-0 flex-1 text-[15px] leading-relaxed">
								{s.problem === "unreadable"
									? "The status file is there but cannot be read, so what customers see is unknown and nothing can be published over it. Put the file right by hand first (docs/status-page.md)."
									: "The status bucket did not answer, so what customers see is unknown."}
							</p>
							<button
								type="button"
								onClick={() => status.refetch()}
								className={buttonClass("secondary")}
							>
								Try again
							</button>
						</div>
					) : (
						<>
							<Prose>{toldInWords(s)}</Prose>
							<div className="flex flex-wrap items-center gap-3 px-6 pb-5">
								<Link
									to="/review/status.publish/public"
									className={buttonClass(quiet ? "secondary" : "primary")}
								>
									Publish an update
								</Link>
								{!quiet ? (
									<Link to="/review/status.clear/public" className={buttonClass("secondary")}>
										Say it is over
									</Link>
								) : null}
							</div>
						</>
					)
				}
			</Answer>
		</Panel>
	);
}

/** The next few rows of the queue, each with the way to it; nothing when
 * nothing is due. */
function DueNext({ queue, now }: { queue: UseQueryResult<QueueRow[]>; now: Date }) {
	const due = queue.data ? needing(queue.data, now) : null;
	// Nothing due, or the first read still on its way and never failed.
	if (due ? due.length === 0 : queue.errorUpdatedAt === 0) return null;
	return (
		<Panel raised title="Due next">
			<Answer of={queue}>
				{(rows) => (
					<>
						<ul className="px-6 pb-3">
							{needing(rows, now)
								.slice(0, NEXT)
								.map((row, i) => (
									<li
										key={`${row.kind}:${row.subject_id}`}
										className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-hairline py-3 first:border-0"
									>
										<span className="min-w-[14rem] flex-1 text-[15px]">
											{kindOf(row, now).title(row)}
										</span>
										<Chip tone={bucketOf(row, now) === "overdue" ? "owed" : "quiet"}>
											{dueLabel(row, now)}
										</Chip>
										<Link
											to={kindOf(row, now).to(row)}
											className={buttonClass(i === 0 ? "primary" : "secondary")}
										>
											{kindOf(row, now).next}
										</Link>
									</li>
								))}
						</ul>
						{(due?.length ?? 0) > NEXT ? (
							<p className="px-6 pb-4 text-[14px]">
								<Link to="/queue" className="link">
									{(due?.length ?? 0) - NEXT} more in the queue
								</Link>
							</p>
						) : null}
					</>
				)}
			</Answer>
		</Panel>
	);
}

/** What each half runs, and whether the API's newest revision became ready. */
function Shipped({
	releases,
	deploy,
}: {
	releases: UseQueryResult<ReleasesReport>;
	deploy: UseQueryResult<DeployStateReport>;
}) {
	const links = useConsole();
	const cloudRun = links ? (
		<a href={links.cloudRun} className="link">
			the Cloud Run console
		</a>
	) : (
		"the Cloud Run console"
	);
	// Unread, or unreadable here: the console is the one to ask.
	const deployed = deploy.data ? deploySentence(deploy.data) : null;
	return (
		<Panel title="Shipped">
			<Answer of={releases}>
				{(report) => (
					<Prose>
						{releasesHeadline(report)}{" "}
						<Link to="/releases" className="link">
							Every release
						</Link>
						.{" "}
						{deployed ? (
							<>
								{deployed}
								{deploy.data?.deploy?.newest === "failed" ? (
									<> Its logs are in {cloudRun}.</>
								) : null}
							</>
						) : deploy.isPending && deploy.errorUpdatedAt === 0 ? null : (
							<>Whether the newest revision became ready, {cloudRun} says.</>
						)}
					</Prose>
				)}
			</Answer>
		</Panel>
	);
}

export function Today() {
	// What the sentence is read off: these five, every minute.
	const queue = useQuery({
		queryKey: ["operator-queue"],
		queryFn: () => get<QueueRow[]>("/api/operator/queue"),
		...LIVE,
	});
	const health = useHealth();
	const deploy = useQuery({
		queryKey: ["deploy-state"],
		queryFn: () => get<DeployStateReport>("/api/operator/deploy-state"),
		...LIVE,
	});
	const releases = useQuery({
		queryKey: ["releases"],
		queryFn: () => get<ReleasesReport>("/api/operator/releases"),
		...LIVE,
	});
	const status = useQuery({
		queryKey: ["public-status"],
		queryFn: () => get<PublicStatus>("/api/operator/status"),
		...LIVE,
	});
	// No check of its own: it says whether a build that was held back still is.
	const freeze = useQuery({
		queryKey: ["deploy-freeze"],
		queryFn: () => get<FreezeState>("/api/operator/deploy-freeze"),
		...LIVE,
	});
	const now = useNow(TICK);
	const said = today(
		{ health, deploy, releases, status, queue },
		now,
		freeze.data?.frozen ?? undefined,
	);

	const audit = useQuery({
		queryKey: ["operator-audit-recent"],
		queryFn: () => get<Row[]>(`/api/operator/audit?limit=${RECENT}`),
	});
	const capacity = useQuery({
		queryKey: ["capacity"],
		queryFn: () => get<CapacityReport>("/api/operator/capacity"),
	});
	const links = useConsole();
	const due = <DueNext key="due" queue={queue} now={now} />;
	const product = (
		<Fragment key="product">
			<HealthPanel />
			<StatusPanel status={status} />
		</Fragment>
	);

	// Every panel fails on its own, the queue's too, so one broken read never
	// hides what the others say.
	return (
		<Page
			title={said.title}
			lead={
				<>
					{said.lead}{" "}
					{said.runbook ? (
						<Link to={`/runbooks/${said.runbook}`} className="link">
							Read the runbook
						</Link>
					) : null}
				</>
			}
			aside={
				said.about === "nothing" ? (
					<div aria-hidden="true" className="size-[72px] shrink-0 rounded-full bg-sun" />
				) : undefined
			}
		>
			{/* With something wrong, its figures and the way to tell customers come
			before what is merely due. */}
			{said.about === "trouble" ? [product, due] : [due, product]}
			<Pair>
				<Panel title="Waiting out a window">
					<Answer of={queue}>
						{(rows) => (
							<Table
								head={["Job", day("Runs")]}
								rows={waitingOut(rows, now).map((row) => [
									<Id key="id">{row.subject_id}</Id>,
									minuteOf(row.due),
								])}
								empty={<Empty title="No job is waiting." />}
							/>
						)}
					</Answer>
				</Panel>
				<Panel title="Storage and coach spend">
					<Answer of={capacity}>
						{(report) => (
							<Facts
								items={[
									[
										"Database",
										formatBytes(report.collections.reduce((s, c) => s + c.storage_bytes, 0)),
									],
									["Coach, this month", dollars(monthSpend(report, now))],
								]}
							/>
						)}
					</Answer>
				</Panel>
			</Pair>
			<Panel title="Done lately" note="The back office's last few commands. Times are UTC.">
				<Answer of={audit}>
					{(rows) => (
						<Table
							head={[day("When"), "Command", "Subject", "By"]}
							rows={rows.map((row) => [
								minuteOf(row.at),
								String(row.command ?? "—"),
								<Id key="s">{String(row.subject_id ?? "—")}</Id>,
								String(row.operator_email ?? "—"),
							])}
							empty={<Empty title="Nothing done yet." />}
						/>
					)}
				</Answer>
			</Panel>
			<Pair>
				<Panel title="Writes refused by a per-account limit">
					{/* Not a count: nothing stores a refusal, by the decision in
					docs/backoffice.md § *Abuse* — the account is in the log line and
					in no document, so "which accounts, this week" is a log query. */}
					<Prose>
						These live in the log, never in a document, so it's a query rather than a count
						{links ? (
							<>
								:{" "}
								<a href={links.apiLog("WRITE_LIMIT_REFUSED", 7)} className="link">
									the accounts refused in the last 7 days
								</a>
							</>
						) : (
							", in the API's log on Google Cloud"
						)}
						. It stays empty until a write ceiling is in force: one set on{" "}
						<Link to="/access" className="link">
							Access
						</Link>
						, an account's own, or a <code>WRITES_PER_MINUTE_*</code> setting.
					</Prose>
				</Panel>
				<Shipped releases={releases} deploy={deploy} />
			</Pair>
		</Page>
	);
}
