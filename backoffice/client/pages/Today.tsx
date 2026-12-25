/**
 * Today: the reason to open the back office (docs/backoffice.md § The
 * pages). One sentence on how both halves stand, running the product
 * (shared/lib/today.ts) and growing it (shared/lib/growing.ts); what is the
 * operator's to do, with the plan's next step after it; what is only worth
 * knowing, beside who came and who stayed; whether the product is up and what
 * customers are told; what it costs, what shipped, and the last few things the
 * back office did. Every figure is one of the reads the other pages make.
 */

import { type UseQueryResult, useQuery } from "@tanstack/react-query";
import { Fragment, type ReactNode, useState } from "react";
import { Link } from "react-router";
import { get } from "@/shared/api/client";
import type {
	AbuseReport,
	CapacityReport,
	DeployStateReport,
	FreezeState,
	GrowthReport,
	HoursReport,
	PlanState,
	PlanStep,
	PublicStatus,
	QueueRow,
	ReleasesReport,
} from "@/shared/api/schema";
import { commandSpec } from "@/shared/commands";
import { useConsole } from "@/shared/lib/console";
import { dollars, formatBytes, minuteOf } from "@/shared/lib/format";
import { growing, loggedTime, nextStep, signedUp } from "@/shared/lib/growing";
import { LIVE, useHealth } from "@/shared/lib/health";
import { doneSaid } from "@/shared/lib/plan";
import { bucketOf, dueLabel, kindOf, worthKnowing, yours } from "@/shared/lib/queue";
import { deploySentence, releasesHeadline } from "@/shared/lib/releases";
import { groupSentence } from "@/shared/lib/results";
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

/** How many of a list's rows are shown until all are asked for. */
const NEXT = 4;
/** How many audit rows. */
const RECENT = 5;
/** How often the sentence is worked out again with nothing new read, so that
 * "running fine" does not outlive the answers behind it. */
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

/** One of the queue's rows: what it is, why it is here, and the way to it. */
function Row({ row, now, first }: { row: QueueRow; now: Date; first: boolean }) {
	const kind = kindOf(row, now);
	return (
		<li className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-hairline py-3 first:border-0">
			<div className="min-w-0 flex-1 basis-60">
				<p className="text-[15px]">{kind.title(row)}</p>
				<p className="text-[14px] text-ink-muted">
					{kind.why}{" "}
					<Link to={`/runbooks/${kind.runbook}`} className="link">
						Runbook<span className="sr-only">: {kind.title(row)}</span>
					</Link>
				</p>
			</div>
			{/* Nothing says how long a row without a day has been true. */}
			{row.since ? (
				<Chip tone={bucketOf(row, now) === "overdue" ? "owed" : "quiet"}>{dueLabel(row, now)}</Chip>
			) : null}
			<Link to={kind.to(row)} className={buttonClass(first ? "primary" : "secondary")}>
				{kind.next}
			</Link>
		</li>
	);
}

function Rows({
	rows,
	now,
	lead = false,
	children,
}: {
	rows: QueueRow[];
	now: Date;
	/** Whether the first is the thing to do. */
	lead?: boolean;
	children?: ReactNode;
}) {
	const [all, setAll] = useState(false);
	const shown = all ? rows : rows.slice(0, NEXT);
	return (
		<>
			<ul className="px-6 pb-3">
				{shown.map((row, i) => (
					<Row key={`${row.kind}:${row.subject_id}`} row={row} now={now} first={lead && i === 0} />
				))}
				{children}
			</ul>
			{rows.length > shown.length ? (
				<div className="px-6 pb-5">
					<button type="button" onClick={() => setAll(true)} className={buttonClass("secondary")}>
						Show all {rows.length}
					</button>
				</div>
			) : null}
		</>
	);
}

/** What is the operator's to do, and after it the plan's next step. Nothing
 * when there is neither. */
function YoursToDo({
	queue,
	step,
	now,
}: {
	queue: UseQueryResult<QueueRow[]>;
	step: PlanStep | null;
	now: Date;
}) {
	const due = queue.data ? yours(queue.data, now) : null;
	const next = step ? (
		<li className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-hairline py-3 first:border-0">
			<div className="min-w-0 flex-1 basis-60">
				<p className="text-[15px]">{step.title}</p>
				<p className="text-[14px] text-ink-muted">{step.why}</p>
			</div>
			{step.minutes ? <Chip>About {step.minutes} min</Chip> : null}
			<Link
				to={`/plan#${step.id}`}
				className={buttonClass(due && due.length === 0 ? "primary" : "secondary")}
			>
				Open the step
			</Link>
		</li>
	) : null;
	// Nothing to do, or the first read still on its way and never failed.
	if (!next && (due ? due.length === 0 : queue.errorUpdatedAt === 0)) return null;
	return (
		<Panel raised title="Yours to do">
			<Answer of={queue}>
				{(rows) => (
					<Rows rows={yours(rows, now)} now={now} lead>
						{next}
					</Rows>
				)}
			</Answer>
			{due ? null : <ul className="px-6 pb-3">{next}</ul>}
		</Panel>
	);
}

/** One figure of the growing half: what it says, or that it was not read. */
const figure = <T,>(read: UseQueryResult<T>, say: (data: T) => string): string =>
	read.data !== undefined ? say(read.data) : read.errorUpdatedAt > 0 ? "Did not answer" : "…";

/** Who came, who used it, who came back, and how far the plan is. */
function Growing({ plan }: { plan: UseQueryResult<PlanState> }) {
	const abuse = useQuery({
		queryKey: ["abuse"],
		queryFn: () => get<AbuseReport>("/api/operator/abuse"),
	});
	const hours = useQuery({
		queryKey: ["hours", "week", 3],
		queryFn: () => get<HoursReport>("/api/operator/hours?unit=week&periods=3"),
	});
	const growth = useQuery({
		queryKey: ["growth", ""],
		queryFn: () => get<GrowthReport>("/api/operator/growth"),
	});
	const reads = [abuse, hours, growth, plan].map((read) => read.dataUpdatedAt).filter(Boolean);
	const day = new Date().toISOString().slice(0, 10);
	return (
		<Panel
			title="Growing it"
			note={
				reads.length > 0
					? `As of ${minuteOf(new Date(Math.min(...reads)).toISOString())} UTC.`
					: undefined
			}
		>
			<Facts
				items={[
					["Signed up", figure(abuse, (report) => signedUp(report.signups_per_day, day))],
					["Logged time", figure(hours, loggedTime)],
					[
						"Came back",
						figure(growth, ({ groups }) => groupSentence(groups) ?? "No group of five yet"),
					],
					[
						"The plan",
						figure(plan, (state) => (state.plan ? doneSaid(state.plan) : NO_PLAN(state))),
					],
				]}
			/>
			<Prose>
				<Link to="/results" className="link">
					Results
				</Link>{" "}
				has the rest.
			</Prose>
		</Panel>
	);
}

const NO_PLAN = ({ problem }: PlanState): string =>
	problem ? "It could not be read" : "There is none yet";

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
	const plan = useQuery({
		queryKey: ["plan"],
		queryFn: () => get<PlanState>("/api/operator/plan"),
	});
	const due = <YoursToDo key="due" queue={queue} step={nextStep(plan.data)} now={now} />;
	const halves = (
		<Pair key="halves">
			<Panel title="Worth knowing" note={queue.data ? "Nothing here is yours to do." : undefined}>
				<Answer of={queue}>
					{(rows) => {
						const others = worthKnowing(rows, now);
						return others.length === 0 ? (
							<Empty title="Nothing else is going on." />
						) : (
							<Rows rows={others} now={now} />
						);
					}}
				</Answer>
			</Panel>
			<Growing plan={plan} />
		</Pair>
	);
	// Said beside "running fine" alone: with something wrong or due, that is the title.
	const grows =
		said.about === "nothing" ? growing(plan.data, now.toISOString().slice(0, 10)) : null;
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
			title={grows ? `${said.title} ${grows}` : said.title}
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
			{said.about === "trouble" ? [product, due, halves] : [due, halves, product]}
			<Pair>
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
				<Shipped releases={releases} deploy={deploy} />
			</Pair>
			<Panel title="Done lately" note="The back office's last few commands. Times are UTC.">
				<Answer of={audit}>
					{(rows) => (
						<Table
							head={[day("When"), "Command", "Subject", "By"]}
							rows={rows.map((row) => [
								minuteOf(row.at),
								commandSpec(String(row.command))?.title ?? String(row.command ?? "—"),
								<Id key="s">{String(row.subject_id ?? "—")}</Id>,
								String(row.operator_email ?? "—"),
							])}
							empty={<Empty title="Nothing done yet." />}
						/>
					)}
				</Answer>
			</Panel>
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
					<Link to="/trust" className="link">
						Limits and abuse
					</Link>
					, an account's own, or a <code>WRITES_PER_MINUTE_*</code> setting.
				</Prose>
			</Panel>
		</Page>
	);
}
