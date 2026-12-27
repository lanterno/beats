/**
 * What every page is made of, in the app's own look: a page header on the
 * sky, cloud-white panels, and inside them tables and fact lists. The tables
 * are tighter than the app's usual spacing on purpose: these pages are lists
 * to scan.
 */

import { type InputHTMLAttributes, type ReactNode, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { plainMessage } from "@/shared/lib/errors";
import { dayOf } from "@/shared/lib/format";
import { useNarrow } from "@/shared/lib/useNarrow";
import { ArrowLeftIcon } from "./icons";

export function Page({
	title,
	lead,
	back,
	aside,
	children,
}: {
	title: string;
	/** The page's point, said in a sentence before anything is shown. */
	lead?: ReactNode;
	back?: { to: string; label: string };
	aside?: ReactNode;
	children: ReactNode;
}) {
	return (
		<>
			<header className="mb-6">
				{back ? (
					<Link
						to={back.to}
						className="link -mt-2 mb-1 inline-flex h-10 items-center gap-1.5 text-[14px]"
					>
						<ArrowLeftIcon className="size-4" />
						{back.label}
					</Link>
				) : null}
				<div className="flex items-start justify-between gap-6">
					<div className="min-w-0">
						<h1 className="font-heading text-[34px] leading-tight font-extrabold break-words">
							{title}
						</h1>
						{lead ? (
							<p className="mt-1.5 max-w-[62ch] text-[16px] leading-relaxed">{lead}</p>
						) : null}
					</div>
					{aside}
				</div>
			</header>
			<div className="flex flex-col gap-[18px]">{children}</div>
		</>
	);
}

/** Two panels side by side, one under the other on a narrow window. A grid
 * without a column of its own takes its widest table's width there, and the
 * page slides sideways: hence `grid-cols-1`, here and on every grid. */
export function Pair({ children }: { children: ReactNode }) {
	return <div className="grid grid-cols-1 gap-[18px] md:grid-cols-2">{children}</div>;
}

export function Panel({
	title,
	note,
	raised = false,
	danger = false,
	className = "",
	children,
}: {
	title?: string;
	note?: ReactNode;
	/** The one panel a screen is about. */
	raised?: boolean;
	/** Its acts are destructive. */
	danger?: boolean;
	className?: string;
	children: ReactNode;
}) {
	const shadow = raised ? "shadow-[var(--shadow-raised)]" : "shadow-[var(--shadow-hairline)]";
	const outline = danger ? "ring-1 ring-persimmon ring-inset" : "";
	return (
		<section className={`rounded-[var(--radius-panel)] bg-panel ${shadow} ${outline} ${className}`}>
			{title ? (
				<header className="px-6 pt-5 pb-2">
					<h2 className="font-heading text-[18px] font-bold">{title}</h2>
					{note ? (
						<p className="mt-0.5 text-[14px] leading-relaxed text-ink-muted">{note}</p>
					) : null}
				</header>
			) : null}
			{children}
		</section>
	);
}

/** A sentence or two inside a panel. */
export function Prose({ children }: { children: ReactNode }) {
	return <p className="px-6 pb-5 text-[15px] leading-relaxed">{children}</p>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
	return (
		<div className="px-6 pt-2 pb-5 text-center">
			<p className="text-[15px] font-bold">{title}</p>
			{children ? <p className="text-[14px] text-ink-muted">{children}</p> : null}
		</div>
	);
}

type ColumnKind = "text" | "figure" | "day";
export type Column = string | { label: string; kind: ColumnKind; unseen?: true };

/** A column of amounts: right-aligned, so the digits line up. */
export const figure = (label: string): Column => ({ label, kind: "figure" });
/** A column of dates or times. */
export const day = (label: string): Column => ({ label, kind: "day" });
/** A column of links and buttons, which say themselves what they are: its
 * heading is read out and not drawn. */
export const unseen = (label: string): Column => ({ label, kind: "text", unseen: true });

const COLUMN: Record<ColumnKind, string> = {
	text: "",
	figure: "text-right font-heading",
	day: "font-heading text-[13px] whitespace-nowrap",
};

const kindOf = (column: Column): ColumnKind => (typeof column === "string" ? "text" : column.kind);
const labelOf = (column: Column): string => (typeof column === "string" ? column : column.label);
const isUnseen = (column: Column): boolean => typeof column !== "string" && column.unseen === true;

/**
 * A box that scrolls what does not fit in it, by the keyboard too: while it
 * holds more than it shows it can be focused, and says what it is. One that
 * holds everything is no stop on the way through the page. It is the frame of
 * what is placed inside it, so a heading that is only read out cannot widen
 * the page from beyond the box's edge.
 */
export function Scroller({
	label,
	className,
	children,
}: {
	label: string;
	className: string;
	children: ReactNode;
}) {
	const box = useRef<HTMLDivElement>(null);
	const [scrolls, setScrolls] = useState(false);
	useEffect(() => {
		const el = box.current;
		if (!el) return;
		const measure = () =>
			setScrolls(el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1);
		// Called once for each as it starts to watch: the box, and what is in it,
		// which grows as rows arrive.
		const watch = new ResizeObserver(measure);
		watch.observe(el);
		if (el.firstElementChild) watch.observe(el.firstElementChild);
		return () => watch.disconnect();
	}, []);
	const reached = scrolls ? { tabIndex: 0, role: "group", "aria-label": label } : {};
	return (
		<div ref={box} className={`relative ${className}`} {...reached}>
			{children}
		</div>
	);
}

/** A table's rows on a phone, a card each: its name first, then every other
 * column beside its heading, and last what can be done with it. The name is
 * the first column of words; a row of dates and figures alone has none. */
function Cards({ head, rows }: { head: Column[]; rows: ReactNode[][] }) {
	const name = head.findIndex((column) => kindOf(column) === "text" && !isUnseen(column));
	const facts = head.flatMap((column, j) => (j === name || isUnseen(column) ? [] : [j]));
	const acts = head.flatMap((column, j) => (isUnseen(column) ? [j] : []));
	return (
		<ul className="pb-3 text-[14px]">
			{rows.map((cells, i) => (
				// biome-ignore lint/suspicious/noArrayIndexKey: as the table's rows, below
				<li key={i} className="border-t border-hairline px-6 py-2.5">
					{name >= 0 ? (
						<div className="mb-1 font-medium break-words">
							<span className="sr-only">{labelOf(head[name] ?? "")}: </span>
							{cells[name]}
						</div>
					) : null}
					<dl>
						{facts.map((j) => (
							<div key={j} className="flex items-baseline justify-between gap-3 py-0.5">
								<dt className="max-w-[55%] shrink-0 text-[13px] text-ink-muted">
									{labelOf(head[j] ?? "")}
								</dt>
								<dd className={`min-w-0 break-words ${COLUMN[kindOf(head[j] ?? "")]}`}>
									{cells[j]}
								</dd>
							</div>
						))}
					</dl>
					{acts.map((j) =>
						cells[j] ? (
							<div key={j} className="flex min-h-10 items-center [&>a]:py-2.5">
								{cells[j]}
							</div>
						) : null,
					)}
				</li>
			))}
		</ul>
	);
}

/** Two columns fit a phone as they are, and more of them are cards there. */
export function Table({
	head,
	rows,
	empty,
}: {
	head: Column[];
	rows: ReactNode[][];
	/** Why it is empty and what fills it. */
	empty: ReactNode;
}) {
	const narrow = useNarrow();
	if (rows.length === 0) return <>{empty}</>;
	if (narrow && head.length > 2) return <Cards head={head} rows={rows} />;
	return (
		<Scroller
			label={`Table that scrolls: ${head.map(labelOf).join(", ")}`}
			className="overflow-x-auto pb-3"
		>
			<table className="w-full text-[14px]">
				<thead>
					<tr className="text-left text-[13px] text-ink-muted">
						{head.map((column) => (
							<th
								key={labelOf(column)}
								scope="col"
								className={`px-2.5 py-1.5 font-medium first:pl-6 last:pr-6 ${kindOf(column) === "figure" ? "text-right" : ""}`}
							>
								{isUnseen(column) ? (
									<span className="sr-only">{labelOf(column)}</span>
								) : (
									labelOf(column)
								)}
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{rows.map((cells, i) => (
						// biome-ignore lint/suspicious/noArrayIndexKey: rows are read-only renderings of API lists with no stable id of their own
						<tr key={i} className="border-t border-hairline hover:bg-wash">
							{cells.map((cell, j) => (
								<td
									// biome-ignore lint/suspicious/noArrayIndexKey: a cell's column is its identity
									key={j}
									className={`px-2.5 py-[7px] align-middle first:pl-6 last:pr-6 ${COLUMN[kindOf(head[j] ?? "")]} ${narrow && j === 0 ? "wrap-anywhere" : ""}`}
								>
									{cell}
								</td>
							))}
						</tr>
					))}
				</tbody>
			</table>
		</Scroller>
	);
}

/** Rows of a label and its value, parted by hairlines. */
export function Facts({ items }: { items: Array<[string, ReactNode]> }) {
	return (
		<dl className="px-6 pb-3">
			{items.map(([label, value]) => (
				<div
					key={label}
					className="flex items-baseline justify-between gap-6 border-t border-hairline py-[7px] text-[14px]"
				>
					<dt className="shrink-0 text-ink-muted">{label}</dt>
					<dd className="min-w-0 text-right break-words">{value}</dd>
				</div>
			))}
		</dl>
	);
}

/** An id: real code, and read as one. */
export function Id({ children }: { children: ReactNode }) {
	return <code className="text-[13px]">{children}</code>;
}

/** Each tint is mixed with the panel's own colour and lets nothing through: a
 * chip also stands on the sky and on a picked row, where its words would not
 * be read against a tint alone. */
const CHIP = {
	quiet: "bg-wash text-ink",
	good: "bg-[color-mix(in_srgb,var(--leaf)_15%,var(--panel-solid))] text-leaf-ink",
	owed: "bg-[color-mix(in_srgb,var(--persimmon)_15%,var(--panel-solid))] text-persimmon-ink",
	/** Watched, or on its way out: not yours to act on, not settled either. */
	warn: "bg-[color-mix(in_srgb,var(--sun)_20%,var(--panel-solid))] text-sun-ink",
} as const;

export function Chip({
	tone = "quiet",
	children,
}: {
	tone?: keyof typeof CHIP;
	children: ReactNode;
}) {
	return (
		<span
			className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[13px] font-medium whitespace-nowrap ${CHIP[tone]}`}
		>
			{children}
		</span>
	);
}

/** How an account stands: a sign-up nobody finished is neither of the others. */
export function StateChip({ suspended, finished }: { suspended: boolean; finished: boolean }) {
	if (suspended) return <Chip tone="owed">Suspended</Chip>;
	return finished ? <Chip tone="good">Active</Chip> : <Chip>Never finished</Chip>;
}

/** How an address stands with an account, and since when. */
export function Standing({ of }: { of: { proved_at: string | null; removed_at: string | null } }) {
	if (of.removed_at) return <Chip tone="owed">Taken off {dayOf(of.removed_at)}</Chip>;
	if (of.proved_at) return <Chip tone="good">Proved {dayOf(of.proved_at)}</Chip>;
	return <Chip>Only typed</Chip>;
}

const BUTTON = {
	/** One to a screen. */
	primary: "bg-sun font-bold text-on-sun",
	secondary: "bg-wash font-medium text-ink hover:bg-wash-strong",
	/** Only ever for what cannot be taken back. */
	danger: "bg-persimmon-ink font-bold text-panel-solid",
} as const;

export function buttonClass(kind: keyof typeof BUTTON): string {
	return `inline-flex h-10 items-center justify-center rounded-full px-5 text-[14px] whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-45 ${BUTTON[kind]}`;
}

export function TextField({
	label,
	className = "",
	...input
}: { label: string } & InputHTMLAttributes<HTMLInputElement>) {
	return (
		<label className={`flex flex-col gap-1 ${className}`}>
			<span className="text-[13px] text-ink-muted">{label}</span>
			<input
				{...input}
				className="h-10 w-full rounded-[var(--radius-tile)] bg-wash px-3.5 text-[14px] text-ink"
			/>
		</label>
	);
}

/** How much of a limit is gone. Past 80% it turns: the line the Attention
 * page counts an account near its cap at. */
export function Meter({ value, max, label }: { value: number; max: number; label: string }) {
	const share = max > 0 ? Math.min(value / max, 1) : 0;
	return (
		// biome-ignore lint/a11y/useSemanticElements: <meter> cannot be drawn as a rounded bar across browsers
		<div
			role="meter"
			aria-label={label}
			aria-valuemin={0}
			aria-valuemax={max}
			aria-valuenow={value}
			className="h-2 rounded-full bg-track"
		>
			<div
				className={`h-full rounded-full ${share >= 0.8 ? "bg-persimmon" : "bg-data"}`}
				style={{ width: `${share * 100}%` }}
			/>
		</div>
	);
}

const widest = (labels: string[]): string =>
	labels.reduce((a, b) => (b.length > a.length ? b : a), "");

/** The lines a chart is read against, the highest first: a round number no bar
 * goes over, its half where that is a figure too, and nothing. */
export function scaleOf(values: readonly number[]): number[] {
	const peak = Math.max(...values, 0);
	if (peak === 0) return [0];
	const ten = 10 ** Math.floor(Math.log10(peak));
	const top = ([1, 2, 4, 6, 10].find((step) => step * ten >= peak) ?? 10) * ten;
	const counts = values.every(Number.isInteger);
	return counts && !Number.isInteger(top / 2) ? [top, 0] : [top, top / 2, 0];
}

/**
 * One count a day, as a strip of bars, with `said` as its accessible name.
 * Hovering a bar names it; the table under it holds every figure, for the
 * keyboard and for anyone who wants the number rather than the shape.
 */
export function DayBars({
	days,
	said,
	unit = "Count",
	show = String,
	each = "day",
}: {
	days: Array<{ day: string; value: number }>;
	said: string;
	/** What the figures are, for the table's column. */
	unit?: string;
	/** How one reads, where a bare number is not it. */
	show?: (value: number) => string;
	/** What one bar is, when it is not a day: "week", "month". */
	each?: string;
}) {
	const [hovered, setHovered] = useState<number | null>(null);
	const scale = scaleOf(days.map((d) => d.value));
	const top = scale[0] || 1;
	const shown = hovered === null ? null : days[hovered];
	const dated = days.filter((d) => d.value > 0).reverse();
	return (
		<figure className="px-6 pt-2 pb-5">
			<div className="flex gap-2">
				<div
					aria-hidden="true"
					className="relative w-fit shrink-0 text-right font-heading text-[12px] leading-none text-ink-muted"
				>
					{/* As wide as the widest, which the others stand over. */}
					<span className="invisible">{widest(scale.map(show))}</span>
					{scale.map((line) => (
						<span
							key={line}
							className="absolute right-0 translate-y-1/2"
							style={{ bottom: `${(line / top) * 100}%` }}
						>
							{show(line)}
						</span>
					))}
				</div>
				<div
					role="img"
					aria-label={said}
					className="relative flex h-32 min-w-0 flex-1 items-end gap-0.5"
					onMouseLeave={() => setHovered(null)}
				>
					{scale.map((line) => (
						<div
							key={line}
							className="pointer-events-none absolute inset-x-0 border-t border-hairline"
							style={{ bottom: `${(line / top) * 100}%` }}
						/>
					))}
					{days.map((d, i) => (
						// biome-ignore lint/a11y/noStaticElementInteractions: the hover only names a bar; the table below carries the same figures
						<div
							key={d.day}
							className="flex h-full min-w-0 flex-1 items-end"
							onMouseEnter={() => setHovered(i)}
						>
							<div
								className={`relative w-full rounded-t-[4px] ${d.value > 0 ? (hovered === i ? "bg-ink" : "bg-data") : "bg-track"}`}
								style={{ height: d.value > 0 ? `${(d.value / top) * 100}%` : "2px" }}
							/>
						</div>
					))}
					{shown && hovered !== null ? (
						<div
							className="pointer-events-none absolute -top-2 -translate-x-1/2 rounded-full bg-ink px-2.5 py-0.5 text-[12px] whitespace-nowrap text-panel-solid"
							style={{
								left: `${Math.min(92, Math.max(8, ((hovered + 0.5) / days.length) * 100))}%`,
							}}
						>
							{shown.day}: {show(shown.value)}
						</div>
					) : null}
				</div>
			</div>
			<figcaption className="mt-1.5 flex justify-between font-heading text-[12px] text-ink-muted">
				<span>{days[0]?.day}</span>
				<span>{days[days.length - 1]?.day}</span>
			</figcaption>
			{dated.length > 0 ? (
				<details className="mt-2 text-[14px]">
					<summary className="link flex h-10 w-fit cursor-pointer items-center">
						See every {each}
					</summary>
					<Scroller label={`Every ${each}`} className="-mx-6 mt-1 max-h-72 overflow-y-auto">
						<Table
							head={[
								day(each === "day" ? "Day" : `${each[0].toUpperCase()}${each.slice(1)} from`),
								figure(unit),
							]}
							rows={dated.map((d) => [d.day, show(d.value)])}
							empty={null}
						/>
					</Scroller>
				</details>
			) : null}
		</figure>
	);
}

export function Loading() {
	return <p className="px-6 pb-5 text-[14px]">Loading…</p>;
}

/**
 * A failure, and what to do about it: the whole page when its one read
 * failed, or, `bare`, inside a panel of a page that has the rest.
 */
export function Failed({
	error,
	onRetry,
	retrying = false,
	bare = false,
}: {
	error: unknown;
	onRetry?: () => void;
	/** It is being tried again at this moment. */
	retrying?: boolean;
	bare?: boolean;
}) {
	const retry = onRetry ? (
		<button
			type="button"
			disabled={retrying}
			onClick={onRetry}
			className={buttonClass("secondary")}
		>
			{retrying ? "Trying again…" : "Try again"}
		</button>
	) : null;
	if (!bare) {
		return (
			<div role="alert">
				<Page title="This could not be read." lead={plainMessage(error)}>
					{retry ? <div>{retry}</div> : null}
				</Page>
			</div>
		);
	}
	return (
		<div role="alert" className="flex flex-wrap items-center justify-between gap-4 px-6 py-5">
			<div className="min-w-0 flex-1">
				<p className="text-[15px] font-bold">That didn't work.</p>
				<p className="text-[14px] text-ink-muted">{plainMessage(error)}</p>
			</div>
			{retry}
		</div>
	);
}
