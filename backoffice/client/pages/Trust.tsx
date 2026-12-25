/**
 * Limits and abuse (docs/backoffice.md § The pages): who is using far more
 * than everyone else, judged from counts alone. A sentence first, then the
 * sign-up signal with its one act, then a single table with a tab per axis,
 * the switches and limits that act on everybody (shared/ui/Switches.tsx), and
 * the two signals kept only in the logs. Drawn from
 * docs/backoffice-mock/screens/Trust.png, less what nothing serves:
 *
 * - the sign-up chart is by day over 90 days, because the read serves
 *   sign-ups by day; this hour is the sentence beneath it;
 * - each axis is its highest 20 and nothing else, so the table has no
 *   "against the median" column, and no "already restricted" one, which
 *   would be a list of restrictions across accounts, a record the control
 *   plane does not keep (docs/backoffice.md § What it does not keep);
 * - writes refused per route are a link, as they are on Today: nothing
 *   stores a refusal.
 *
 * The controls on an account (limits, suspension, revoking one device) stay
 * on its own page, so the dangerous act is never a click away from a list
 * of suspects.
 */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { get } from "@/shared/api/client";
import type { AbuseReport, SignupWave } from "@/shared/api/schema";
import { useConsole } from "@/shared/lib/console";
import { counted, dollars, everyDay } from "@/shared/lib/format";
import { handOver } from "@/shared/lib/handover";
import { buttonClass, DayBars, Empty, figure, Id, Page, Panel, Prose, Table } from "@/shared/ui";
import { Answer, AsOf } from "@/shared/ui/Answer";
import { Switches } from "@/shared/ui/Switches";

/** The page's first sentence. Only the sign-up signal is judged, and by the
 * API (`above_usual`), never here: the table is a ranking with nothing to
 * hold it against, so the sentence never calls it ordinary. */
export function trustHeadline(wave: SignupWave | null | undefined): string {
	if (!wave) return "Who is using far more than everyone else.";
	if (wave.largest_group !== null && wave.largest_group !== undefined) {
		return "One network stands out in this hour's sign-ups.";
	}
	if (wave.above_usual) return "More people are signing up than usual this hour.";
	return "This hour's sign-ups are ordinary.";
}

/** "84 sign-ups since 09:00 UTC, usually about 14". */
export function waveTitle(wave: SignupWave): string {
	const usual = wave.usual === 0 ? "usually none" : `usually about ${wave.usual}`;
	return `${counted(wave.completed, "sign-up", "sign-ups")} since ${wave.hour.slice(11, 13)}:00 UTC, ${usual}`;
}

/**
 * The hour's sign-ups in words. The network is "Network A", never its key;
 * the key travels only into the slow-down's review, in navigation state.
 */
export function waveSentence(wave: SignupWave): string {
	if (wave.largest_group === null || wave.largest_group === undefined) {
		return "No network is large enough to show.";
	}
	return `Network A is ${wave.largest_group} of them. Of all ${wave.completed} accounts created this hour, ${wave.accounts_with_writes} ${wave.accounts_with_writes === 1 ? "has" : "have"} written anything; which of those are Network A's is not recorded, and will not be.`;
}

/** One tab per axis, each the read's highest 20. */
export const AXES = [
	{ id: "coach", label: "Coach spend", head: "This month", over: "this month" },
	{ id: "flow", label: "Flow windows", head: "Today", over: "today" },
	{ id: "sessions", label: "Sessions", head: "Last 7 days", over: "in the last 7 days" },
	{ id: "reports", label: "Report links", head: "Links", over: "by report links held" },
	{
		id: "webhooks",
		label: "Webhook domains",
		head: "Webhooks",
		over: "by webhooks pointing there",
	},
	{ id: "devices", label: "Devices", head: "Paired", over: "by devices paired" },
] as const;

export type Axis = (typeof AXES)[number]["id"];

/** One axis's rows: an account and a figure, or, for webhooks, a domain and a count. */
export function axisRows(
	report: AbuseReport,
	axis: Axis,
): Array<{ user_id?: string; domain?: string; value: number }> {
	switch (axis) {
		case "coach":
			return report.coach_spend_per_account;
		case "flow":
			return report.flow_windows_per_account_today;
		case "sessions":
			return report.sessions_created_7d_per_account;
		case "reports":
			return report.report_links_per_account;
		case "webhooks":
			return report.webhook_domains;
		case "devices":
			return report.devices_per_account;
	}
}

/** The table's note: how many it shows, and over what. */
export function axisNote(axis: Axis, shown: number): string {
	const { over } = AXES.find((a) => a.id === axis) ?? AXES[0];
	if (shown === 0) return `Nothing to rank ${over}.`;
	return shown === 1 ? `The only one ${over}.` : `The highest ${shown} ${over}.`;
}

function SignupPanel({ report }: { report: AbuseReport }) {
	const wave = report.signup_wave;
	const days = everyDay(report.signups_per_day, 90, new Date());
	const total = days.reduce((sum, d) => sum + d.value, 0);
	const busiest = days.reduce((best, d) => (d.value > best.value ? d : best), days[0]);
	const said =
		total === 0
			? "Nobody has signed up in the last 90 days."
			: `${counted(total, "person", "people")} signed up in the last 90 days. The busiest day was ${busiest.day}, with ${busiest.value}.`;
	const slow = wave?.largest_key
		? handOver("/review/control.set/signups", { network: wave.largest_key })
		: null;
	return (
		<Panel raised title={wave ? waveTitle(wave) : "Sign-ups"} note={said}>
			{total > 0 ? <DayBars days={days} said={said} unit="Sign-ups" /> : null}
			{wave || total > 0 ? (
				<div className="flex flex-wrap items-center gap-x-6 gap-y-3 px-6 pb-5">
					<p className="min-w-[16rem] flex-1 text-[15px] leading-relaxed">
						{wave
							? `${waveSentence(wave)} Offices, universities, carrier networks and an organisation onboarding its staff all look like this.`
							: null}
					</p>
					{slow ? (
						<Link {...slow} className={buttonClass("primary")}>
							Slow sign-ups from Network A
						</Link>
					) : null}
					<Link to="/review/control.set/signups" className={buttonClass("secondary")}>
						Slow or pause all sign-ups
					</Link>
				</div>
			) : (
				<div className="pb-5" />
			)}
		</Panel>
	);
}

function OutlierTable({ report }: { report: AbuseReport }) {
	const [axis, setAxis] = useState<Axis>("coach");
	const spec = AXES.find((a) => a.id === axis) ?? AXES[0];
	const rows = axisRows(report, axis);
	const show = axis === "coach" ? dollars : String;
	return (
		<Panel title="Far above everyone else" note={axisNote(axis, rows.length)}>
			<div className="px-6 pb-3">
				{/* biome-ignore lint/a11y/useSemanticElements: a fieldset cannot be a rounded flex track across browsers */}
				<div
					role="group"
					aria-label="Which count"
					className="inline-flex flex-wrap gap-1 rounded-[22px] bg-wash p-1"
				>
					{AXES.map((a) => (
						<button
							key={a.id}
							type="button"
							aria-pressed={a.id === axis}
							onClick={() => setAxis(a.id)}
							className={`inline-flex h-9 items-center rounded-full px-3.5 text-[14px] ${
								a.id === axis
									? "bg-panel-solid font-bold shadow-[var(--shadow-hairline)]"
									: "hover:bg-wash-strong"
							}`}
						>
							{a.label}
						</button>
					))}
				</div>
			</div>
			<Table
				head={[axis === "webhooks" ? "Domain" : "Account", figure(spec.head)]}
				rows={rows.map((r) => [
					r.user_id ? (
						<Link key={r.user_id} to={`/accounts/${r.user_id}`} className="link">
							<Id>{r.user_id}</Id>
						</Link>
					) : (
						r.domain
					),
					show(r.value),
				])}
				empty={<Empty title={axisNote(axis, 0)} />}
			/>
		</Panel>
	);
}

export function Trust() {
	// A refusal and a restore's size are facts about a request, logged and
	// counted and never stored (docs/backoffice.md § The pages, Trust and
	// safety), so they are links rather than rows: into this deployment's
	// project, and none off Google Cloud.
	const links = useConsole();
	const abuse = useQuery({
		queryKey: ["abuse"],
		queryFn: () => get<AbuseReport>("/api/operator/abuse"),
	});

	return (
		<Page
			title={trustHeadline(abuse.data?.signup_wave)}
			lead="Who is using far more than everyone else, judged from counts alone. An outlier is a question, not a verdict: offices, teams and heavy users sit out here too."
		>
			{/* Its read goes over much of the database. The switches are for the day it
			does not answer, so they never wait for it. */}
			{abuse.data ? (
				<>
					<AsOf of={abuse} />
					<SignupPanel report={abuse.data} />
					<OutlierTable report={abuse.data} />
				</>
			) : (
				<Panel title="Sign-ups and heavy use">
					<Answer of={abuse}>{() => null}</Answer>
				</Panel>
			)}
			<Switches />
			<Panel
				title="Writes refused by the limits"
				note="Counted by route and kept in the logs, never stored against an account."
			>
				<Prose>
					It stays empty until a write limit is set. Restores are logged the same way, with their
					size
					{links ? (
						<>
							:{" "}
							<a href={links.apiLog("IMPORT_RECEIVED", 30)} className="link">
								each restore of the last 30 days
							</a>
							, with the account that sent it.
						</>
					) : (
						". Cloud Logging and Cloud Monitoring have both, on Google Cloud."
					)}
				</Prose>
				{links ? (
					<div className="flex flex-wrap gap-2 px-6 pb-5">
						<a href={links.apiLog("WRITE_LIMIT_REFUSED", 7)} className={buttonClass("secondary")}>
							Open the query in Cloud Logging
						</a>
						<a href={links.apiMetric("write_limit_refusals")} className={buttonClass("secondary")}>
							See them by route
						</a>
						<a href={links.apiMetric("import_bytes")} className={buttonClass("secondary")}>
							See restores by size
						</a>
					</div>
				) : null}
			</Panel>
		</Page>
	);
}
