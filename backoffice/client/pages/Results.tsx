/**
 * Results (docs/backoffice.md § The pages): who came, and who stayed. The
 * regulars first, the one number to steer by; then the people of each week
 * they signed up in, and how many of them came back; then the hours everyone
 * logged; then what little is known of where they came from and what they use.
 * Totals alone: nobody is on this page, no group is under five, and a sign-up
 * is never tied to where it came from.
 */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { get } from "@/shared/api/client";
import type {
	GrowthReport,
	HeardOf,
	HoursReport,
	HoursUnit,
	SheetPresses,
} from "@/shared/api/schema";
import { whole } from "@/shared/lib/format";
import {
	cameBack,
	forClaude,
	groupSentence,
	heardAllTold,
	leftOut,
	resultsHeadline,
	usedWith,
	waitingSentence,
	weekSpan,
} from "@/shared/lib/results";
import {
	everyBucket,
	hoursHeadline,
	hoursOf,
	hoursSentence,
	pressedByWeek,
	SPANS,
	UNITS,
} from "@/shared/lib/usage";
import {
	buttonClass,
	DayBars,
	Empty,
	Facts,
	Failed,
	figure,
	Loading,
	Page,
	Panel,
	Prose,
	Table,
	TextField,
} from "@/shared/ui";

function Tile({ label, value, note }: { label: string; value: string; note?: string }) {
	return (
		<div className="flex flex-col gap-1.5 rounded-[var(--radius-tile)] bg-wash px-5 py-4">
			<p className="text-[13px] text-ink-muted">{label}</p>
			<p className="font-heading text-[28px] leading-none font-extrabold">{value}</p>
			{note ? <p className="text-[13px] text-ink-muted">{note}</p> : null}
		</div>
	);
}

function Choice<T extends string | number>({
	label,
	options,
	value,
	onChange,
}: {
	label: string;
	options: ReadonlyArray<{ id: T; label: string }>;
	value: T;
	onChange: (id: T) => void;
}) {
	return (
		<fieldset className="flex flex-wrap gap-1">
			<legend className="sr-only">{label}</legend>
			{options.map((o) => (
				<button
					key={o.id}
					type="button"
					aria-pressed={o.id === value}
					onClick={() => onChange(o.id)}
					className={`h-9 rounded-full px-3.5 text-[14px] ${
						o.id === value ? "bg-wash-strong font-bold" : "hover:bg-wash"
					}`}
				>
					{o.label}
				</button>
			))}
		</fieldset>
	);
}

/** The regulars, over everybody and over who came since a day the reader picks. */
function RegularsPanel({
	report,
	since,
	onSince,
}: {
	report: GrowthReport;
	since: string;
	onSince: (day: string) => void;
}) {
	const { everybody, since_then: then } = report;
	return (
		<Panel
			raised
			title="The regulars"
			note="People who logged time in three different weeks, the last within 14 days."
		>
			<div className="grid grid-cols-1 gap-3 px-6 pt-1 pb-4 sm:grid-cols-2">
				<Tile
					label="Of everybody"
					value={whole(everybody.regulars ?? 0)}
					note={`of ${whole(everybody.people)}`}
				/>
				{then ? (
					<Tile
						label={`Of those who came since ${report.since}`}
						value={then.regulars === null ? "Too few" : whole(then.regulars)}
						note={
							then.regulars === null
								? `${whole(then.people)} came; it is said from five up`
								: `of ${whole(then.people)}`
						}
					/>
				) : null}
			</div>
			<div className="px-6 pb-5">
				<TextField
					type="date"
					label="Count those who came since"
					value={since}
					onChange={(event) => onSince(event.target.value)}
					className="max-w-[14rem]"
				/>
			</div>
		</Panel>
	);
}

function GroupsPanel({ report }: { report: GrowthReport }) {
	const waiting = waitingSentence(report);
	return (
		<Panel
			title="Who came back"
			note="By the week they signed up in, named by its Monday. Weeks are joined until they hold five people. A day in place of a figure is when it will be known."
		>
			<Table
				head={[
					"Week",
					figure("Signed up"),
					figure("Logged time"),
					figure("On a second day, first week"),
					figure("In days 7 to 13"),
					figure("In days 28 to 34"),
				]}
				rows={report.groups.map((group) => [
					<span key={group.since} className="whitespace-nowrap">
						{weekSpan(group)}
					</span>,
					whole(group.people),
					whole(group.logged),
					...[group.second_day, group.second_week, group.fifth_week].map((window) => (
						<span
							key={window.closes}
							className={`whitespace-nowrap ${window.people === null ? "text-[13px] text-ink-muted" : ""}`}
						>
							{cameBack(window, group.people)}
						</span>
					)),
				])}
				empty={<Empty title="There is no group of five yet." />}
			/>
			{waiting ? <Prose>{waiting}</Prose> : null}
		</Panel>
	);
}

/** What everyone logged, over a span the reader picks. */
function HoursPanel() {
	const [unit, setUnit] = useState<HoursUnit>("week");
	const [periods, setPeriods] = useState<number>(SPANS.week[0]);
	const { data, error, refetch } = useQuery({
		queryKey: ["hours", unit, periods],
		queryFn: () => get<HoursReport>(`/api/operator/hours?unit=${unit}&periods=${periods}`),
		placeholderData: (previous) => previous,
	});
	if (error || !data)
		return (
			<Panel title="Hours logged">
				{error ? <Failed bare error={error} onRetry={() => refetch()} /> : <Loading />}
			</Panel>
		);
	// Of what is drawn: until the unit just picked has answered, the last one's.
	const spec = UNITS.find((u) => u.id === data.unit) ?? UNITS[0];
	const picked = UNITS.find((u) => u.id === unit) ?? UNITS[0];
	const drawn = everyBucket(data.buckets, data.since, data.unit, data.periods);
	const said = hoursSentence(drawn, data.unit);
	const pickUnit = (next: HoursUnit) => {
		setUnit(next);
		setPeriods(SPANS[next][0]);
	};
	return (
		<Panel
			title="Hours logged"
			note={`${hoursHeadline(data)} Across everyone, your own and organisations' too, in UTC. A session counts on the day it started, once it has ended.`}
		>
			<div className="flex flex-wrap items-center gap-x-6 gap-y-2 px-6 pb-2">
				<Choice label="Bucket" options={UNITS} value={unit} onChange={pickUnit} />
				<Choice
					label="Span"
					options={SPANS[unit].map((n) => ({ id: n, label: `${n} ${picked.many}` }))}
					value={periods}
					onChange={setPeriods}
				/>
			</div>
			<DayBars days={drawn} said={said} unit="Hours" show={hoursOf} each={spec.one} />
			<Prose>{said}</Prose>
			<Facts
				items={[
					["Hours, all told", hoursOf(data.total_hours)],
					["Hours this month, UTC", hoursOf(data.this_month_hours)],
					["Sessions, all told", whole(data.total_sessions)],
					["People who ever logged any", whole(data.accounts_ever)],
				]}
			/>
		</Panel>
	);
}

function CopyForClaude({ text }: { text: () => string }) {
	const [said, setSaid] = useState("");
	const copy = async () => {
		try {
			await navigator.clipboard.writeText(text());
			setSaid("Copied. Paste it into the chat.");
		} catch {
			setSaid("This browser did not let it be copied.");
		}
	};
	return (
		<div className="flex flex-wrap items-center gap-x-4 gap-y-2">
			<button type="button" onClick={copy} className={buttonClass("primary")}>
				Copy for Claude
			</button>
			<p role="status" className="text-[14px]">
				{said}
			</p>
		</div>
	);
}

export function Results() {
	const [params, setParams] = useSearchParams();
	const asked = params.get("since") ?? "";
	const since = /^\d{4}-\d{2}-\d{2}$/.test(asked) ? asked : "";
	const growth = useQuery({
		queryKey: ["growth", since],
		queryFn: () => get<GrowthReport>(`/api/operator/growth${since ? `?since=${since}` : ""}`),
		placeholderData: (previous) => previous,
	});
	const heard = useQuery({
		queryKey: ["heard-of"],
		queryFn: () => get<HeardOf[]>("/api/operator/heard-of"),
	});
	const presses = useQuery({
		queryKey: ["sheet-presses"],
		queryFn: () => get<SheetPresses[]>("/api/operator/sheet-presses"),
	});
	const weeks = useQuery({
		queryKey: ["hours", "week", SPANS.week[0]],
		queryFn: () => get<HoursReport>(`/api/operator/hours?unit=week&periods=${SPANS.week[0]}`),
	});
	if (growth.error) return <Failed error={growth.error} onRetry={() => growth.refetch()} />;
	if (!growth.data) return <Loading />;

	const report = growth.data;
	const told = heardAllTold(heard.data ?? []);
	const pressed = pressedByWeek(presses.data ?? []);
	const used = usedWith(report);
	const sentence = groupSentence(report.groups);
	return (
		<Page
			title={resultsHeadline(report.everybody)}
			lead={`${sentence ? `${sentence} ` : ""}${leftOut(report)}`}
		>
			<CopyForClaude
				text={() =>
					forClaude({
						report,
						heard: heard.data,
						presses: presses.data,
						weeks: weeks.data?.buckets,
						today: new Date().toISOString().slice(0, 10),
					})
				}
			/>
			<RegularsPanel
				report={report}
				since={since}
				onSince={(day) => setParams(day ? { since: day } : {}, { replace: true })}
			/>
			<GroupsPanel report={report} />
			<HoursPanel />
			{heard.error || told.places.length + told.others > 0 ? (
				<Panel
					title="Where they heard of it"
					note="One tap after a first finished session, over the last 13 months. Kept as these numbers only, so no sign-up is tied to a place."
				>
					{heard.error ? (
						<Failed bare error={heard.error} onRetry={() => heard.refetch()} />
					) : (
						<Table
							head={["Place", figure("People")]}
							rows={[
								...told.places.map(({ place, people }) => [
									<span key={place} className="inline-block first-letter:uppercase">
										{place}
									</span>,
									whole(people),
								]),
								...(told.others > 0
									? [["Places that fewer than five named, together", whole(told.others)]]
									: []),
							]}
							empty={null}
						/>
					)}
				</Panel>
			) : null}
			{used.length > 0 ? (
				<Panel
					title="What they use it with, and for"
					note="How many people, each from five up. One person may be in several."
				>
					<Table head={["People who", figure("People")]} rows={used} empty={null} />
				</Panel>
			) : null}
			{presses.error || pressed.length > 0 ? (
				<Panel
					title="What the month sheet's readers want"
					note="Presses on the three links under the public month sheet, by week. They come from visitors with no account, and nothing about them is kept."
				>
					{presses.error ? (
						<Failed bare error={presses.error} onRetry={() => presses.refetch()} />
					) : (
						<Table
							head={["Week of", "Presses"]}
							rows={pressed.map((one) => [one.week, one.said])}
							empty={null}
						/>
					)}
				</Panel>
			) : null}
		</Page>
	);
}
