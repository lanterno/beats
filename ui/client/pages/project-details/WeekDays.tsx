/**
 * WeekDays — the open week's seven days, once: each weekday with what the
 * contract expected of it, what was worked and its sessions underneath;
 * today open, the others one line that opens on click. Holidays and
 * absences sit on the day they cost. The running beat is a live row on
 * today. Older weeks are reached with ‹ › (the open week is in the URL).
 * Every day up to today opens, an empty one too: "Add hours" is in it, for a
 * session the timer missed (docs/work-contracts.md, decision 7).
 *
 * A day's figure is the API's — `/contract/week` on a governed week, the
 * ledger elsewhere — so it agrees with the standing above and the ledger
 * below; the sessions are grouped by the same local-start-day rule
 * (`groupSessionsByLocalDay`), so they add up to it. Where the contract counts
 * hours on other projects, a day's are one line of their own under its sessions.
 */

import { ChevronLeft, ChevronRight, Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigationType } from "react-router";
import { toast } from "sonner";
import { ABSENCE_TYPE_LABELS } from "@/entities/absence";
import { SessionNotes, useSessionNotes } from "@/entities/assistant-note";
import type { ProjectBilling } from "@/entities/billing";
import { BillableSwitch, entryBillable } from "@/entities/billing";
import { useProjectGitActivityByWeek } from "@/entities/github";
import { useFocusScores, useRefreshFocusScores } from "@/entities/intelligence";
import { useProjectPlannedByWeek } from "@/entities/planning";
import type {
	ContractDay,
	ContractWeek,
	LedgerNoteKind,
	LedgerWeek,
	ProjectWithDuration,
} from "@/entities/project";
import {
	balanceTone,
	countedDays,
	countingProject,
	useProjects,
	weekNumber,
	weekRange,
} from "@/entities/project";
import type { Session } from "@/entities/session";
import {
	groupSessionsByLocalDay,
	SessionEditForm,
	useDeleteSession,
	useSessions,
	useUpdateSession,
} from "@/entities/session";
import { LogSessionForm } from "@/features/quick-log";
import { describeError } from "@/shared/api";
import {
	addIsoDays,
	browserTimeZone,
	cn,
	describeWhen,
	getDayName,
	mondayOfIso,
	parseIsoDate,
	parseUtcIso,
	useNow,
} from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { clock, hours1, hoursMinutes } from "./dates";
import { LABEL, LINKISH, LIVE_DOT, NAV_BUTTON, SUB, TINT, TINT_PILL, TONE } from "./styles";
import { useLockedDays } from "./useLockedDays";
import type { CountedBeat, RunningBeat } from "./useRunningBeat";

export interface WeekDaysProps {
	project: ProjectWithDuration;
	todayIso: string;
	/** The open week's Monday. */
	weekOf: string;
	onWeekChange: (weekOf: string) => void;
	/** `/contract/week` for the open week, on a day job with a contract. */
	contractWeek?: ContractWeek;
	/** The ledger's week, for a day's figure where the contract does not govern. */
	ledgerWeek?: LedgerWeek;
	/** A day that was asked for, on the way here: open beside today, and scrolled to. */
	openDay?: string;
	/** The timer, when it runs on this project. */
	running: RunningBeat | null;
	/** The timer, when it runs on another project whose hours this one's contract counts. */
	counted?: CountedBeat | null;
	/**
	 * A billed project's billing and every entry mark: each finished session
	 * then carries its Billable pill. The running one has none — it is not
	 * billed until it stops.
	 */
	billing?: { billing: ProjectBilling; overrides: ReadonlyMap<string, boolean> };
	/** "Change" on a day off: the booking dialog on that day, with what the day holds. */
	onChangeAbsence: (dateIso: string, absence: DayAbsence) => void;
	/** "Book time off" on a weekday the contract governs: the booking dialog on that day. */
	onBookTimeOff?: (dateIso: string) => void;
}

type DayAbsence = NonNullable<ContractDay["absence"]>;

interface DayModel {
	date: string;
	/** "Mon". */
	name: string;
	/** "7", or "12–13" for the folded weekend. */
	number: string;
	/** Saturday and Sunday as one row, under Saturday's date; opening it splits them. */
	folded?: boolean;
	sessions: Session[];
	live: boolean;
	/** Hours. */
	worked: number;
	/** The part of them on other projects, which the contract here counts. */
	elsewhere: number;
	/** Hours the contract expected; undefined off a governed week. */
	expected?: number;
	/** A holiday or an absence on the day; `absence` is what "Change" opens. */
	off?: { kind: LedgerNoteKind; label: string; note?: string; absence?: DayAbsence };
	/** A weekday of a governed week with nothing off: time off can be booked on it. */
	bookable: boolean;
	isToday: boolean;
}

const ROW =
	"grid grid-cols-[124px_minmax(0,1fr)_auto] @max-[560px]/content:grid-cols-[78px_minmax(0,1fr)_auto] gap-3 @max-[560px]/content:gap-2 items-center px-3 @max-[560px]/content:px-2 py-[9px] rounded-2xl -mx-1.5 my-0.5";
/**
 * The day's toggle: a real button over the day's name whose ::after stretches
 * across the row, so a click anywhere on the row opens it while "Change" (a
 * sibling, lifted above it) stays its own control — a button cannot hold one.
 */
const TOGGLE =
	"text-left cursor-pointer rounded-2xl focus-visible:outline-hidden after:absolute after:inset-0 after:rounded-2xl focus-visible:after:ring-2 focus-visible:after:ring-ring";
/** "Add hours" and "Book time off", on a day's row and in the day once it is open. */
const ACTION = cn(LINKISH, "relative z-10 shrink-0 inline-flex items-center gap-1 h-6");
const OP =
	"grid place-items-center w-6 h-6 rounded-full text-muted-foreground hover:bg-sidebar-accent hover:text-foreground transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";

function dayNumber(iso: string): string {
	return String(parseIsoDate(iso)?.getDate() ?? "");
}

function isoOfTimestamp(timestamp: string): string {
	const d = parseUtcIso(timestamp);
	const y = d.getFullYear();
	const m = String(d.getMonth() + 1).padStart(2, "0");
	const day = String(d.getDate()).padStart(2, "0");
	return `${y}-${m}-${day}`;
}

/** The seven days as rows, Saturday and Sunday folded into one when both are empty and unopened. */
function buildDays(
	weekOf: string,
	todayIso: string,
	sessions: Session[],
	contractWeek: ContractWeek | undefined,
	ledgerWeek: LedgerWeek | undefined,
	running: RunningBeat | null,
	now: number,
	keepsRow: (date: string) => boolean,
): DayModel[] {
	const governed = contractWeek?.expected !== undefined;
	const byDay = groupSessionsByLocalDay(sessions, weekOf);
	const liveDate = running ? isoOfTimestamp(running.since) : null;
	const liveHours = running
		? Math.max(0, now - parseUtcIso(running.since).getTime()) / 3_600_000
		: 0;

	const days: DayModel[] = byDay.map((day, i) => {
		const contractDay = contractWeek?.days[i];
		const live = liveDate === day.date;
		const worked =
			contractDay?.worked ??
			(ledgerWeek && countedDays(ledgerWeek)[i]) ??
			day.totalMinutes / 60 + (live ? liveHours : 0);
		let off: DayModel["off"];
		if (contractDay?.holiday) {
			// An absence stored on a holiday (booked before the region was set)
			// costs nothing either way, but keeps a Change so it can be removed.
			off = { kind: "holiday", label: contractDay.holiday, absence: contractDay.absence };
		} else if (contractDay?.absence) {
			const a = contractDay.absence;
			off = {
				kind: a.type,
				label: `${ABSENCE_TYPE_LABELS[a.type]}${a.halfDay ? " ½" : ""}`,
				note: a.note || undefined,
				absence: a,
			};
		}
		return {
			date: day.date,
			name: getDayName(parseIsoDate(day.date) ?? new Date(0), "short"),
			number: dayNumber(day.date),
			sessions: day.sessions,
			live,
			worked,
			elsewhere: contractDay?.workedElsewhere ?? 0,
			expected: governed ? contractDay?.expected : undefined,
			off,
			bookable: governed && i < 5 && off === undefined,
			isToday: day.date === todayIso,
		};
	});

	const [sat, sun] = [days[5], days[6]];
	const empty = (d: DayModel) =>
		d.sessions.length === 0 &&
		!d.live &&
		!d.off &&
		d.elsewhere <= 0 &&
		!(d.expected !== undefined && d.expected > 0);
	// Today keeps its own row, open by default, whatever the weekend holds.
	if (
		empty(sat) &&
		empty(sun) &&
		!sat.isToday &&
		!sun.isToday &&
		!keepsRow(sat.date) &&
		!keepsRow(sun.date)
	) {
		return [
			...days.slice(0, 5),
			{
				...sat,
				name: "Sat–Sun",
				number: `${sat.number}–${sun.number}`,
				folded: true,
				worked: 0,
				isToday: sat.isToday || sun.isToday,
			},
		];
	}
	return days;
}

/** "7.1 of 6.7 +0.4", "— of 6.7", "nothing expected", "7.1 h", "—". */
function Figure({ day, closed }: { day: DayModel; closed: boolean }) {
	const of = "text-muted-foreground font-medium";
	if (day.expected === undefined) {
		return day.worked > 0 ? (
			<>
				{hours1(day.worked)} <span className={of}>h</span>
			</>
		) : (
			<span className={of}>—</span>
		);
	}
	if (day.expected <= 0) {
		return day.worked > 0 ? (
			<>
				{hours1(day.worked)} <span className={of}>h · nothing expected</span>
			</>
		) : (
			// On a narrow day off the tint already says so; the room goes to its note.
			<span className={cn(of, day.off && "@max-[560px]/content:hidden")}>nothing expected</span>
		);
	}
	if (day.worked <= 0) {
		return (
			<span className={of}>
				— of {hours1(day.expected)}
				<span className="inline-block min-w-[3.2em]" />
			</span>
		);
	}
	const delta = day.worked - day.expected;
	const tone = balanceTone(delta);
	return (
		<>
			{hours1(day.worked)} <span className={of}>of {hours1(day.expected)}</span>
			<span className={cn("text-[11.5px] min-w-[3.2em] text-right", closed ? TONE[tone] : "")}>
				{closed
					? tone === "even"
						? "0.0"
						: `${delta > 0 ? "+" : "−"}${Math.abs(delta).toFixed(1)}`
					: ""}
			</span>
		</>
	);
}

export function WeekDays({
	project,
	todayIso,
	weekOf,
	onWeekChange,
	contractWeek,
	ledgerWeek,
	openDay,
	running,
	counted,
	billing,
	onChangeAbsence,
	onBookTimeOff,
}: WeekDaysProps) {
	const thisMonday = mondayOfIso(todayIso);
	const isCurrent = weekOf === thisMonday;
	const { data: sessions, refetch } = useSessions(project.id);
	const { data: allProjects } = useProjects();
	const updateSession = useUpdateSession();
	const deleteSession = useDeleteSession();
	const { data: focusScores } = useFocusScores(weekOf);
	const refreshFocusScores = useRefreshFocusScores();
	const { byMondayIso: planned } = useProjectPlannedByWeek(project.id, [weekOf]);
	const { byMondayIso: commits } = useProjectGitActivityByWeek(project.id, [weekOf]);
	const now = useNow();
	// The zone the API buckets the report in, so the pill counts the day it does.
	const tz = browserTimeZone();

	// On a managed assignment the absences are the organisation's to write:
	// no booking or changing here, only the request flow in the rail.
	const managed = project.organisation?.contractManaged === true;

	const [open, setOpen] = useState<Record<string, boolean>>({});
	const [editing, setEditing] = useState<string | null>(null);
	const [confirming, setConfirming] = useState<string | null>(null);
	// The day whose form for a past session is open.
	const [adding, setAdding] = useState<string | null>(null);
	const listRef = useRef<HTMLDivElement>(null);

	const isOpen = (date: string) => open[date] ?? (date === todayIso || date === openDay);
	const toggle = ({ date, folded }: DayModel) =>
		setOpen((prev) =>
			folded
				? { ...prev, [date]: true, [addIsoDays(date, 1)]: true }
				: { ...prev, [date]: !isOpen(date) },
		);

	const isLocked = useLockedDays(project);
	/** Hours are added to a day that has come, in no month that is approved and so locked. */
	const takesHours = (date: string) => date <= todayIso && !project.archived && !isLocked(date);
	const startAdding = (date: string) => {
		setOpen((prev) => ({ ...prev, [date]: true }));
		setAdding(date);
	};
	const stopAdding = (date: string) => {
		setAdding(null);
		// The form had the focus, and the day's own button is always there to take it.
		listRef.current?.querySelector<HTMLElement>(`[data-day="${date}"] button`)?.focus();
	};

	// Once the sessions are there, since they move the rows. After the page's own scroll to
	// its top (`Layout`), which is a layout effect. A reload or Back (POP) has the day in its
	// state still, and nobody asked for it again there.
	const loaded = sessions !== undefined;
	const arrived = useNavigationType() !== "POP";
	useEffect(() => {
		if (!openDay || !loaded || !arrived) return;
		listRef.current
			?.querySelector(`[data-day="${openDay}"]`)
			?.scrollIntoView?.({ block: "center" });
	}, [openDay, loaded, arrived]);

	const days = buildDays(
		weekOf,
		todayIso,
		sessions ?? [],
		contractWeek,
		ledgerWeek,
		running,
		now,
		// Once opened a weekend stays two rows: folding would take the button under the focus.
		(date) => open[date] !== undefined || isOpen(date),
	);
	// What assistants left on the week's sessions, under each one's row and apart from its own note.
	const assistantNotes = useSessionNotes(days.flatMap((day) => day.sessions.map((s) => s.id)));
	const focusByBeat = new Map((focusScores ?? []).map((f) => [f.beat_id, f.score]));

	const handleSave = async (
		sessionId: string,
		startTime: string,
		endTime: string,
		projectIdForSession: string,
		note: string,
	) => {
		const session = sessions?.find((s) => s.id === sessionId);
		if (!session) return;
		try {
			await updateSession.mutateAsync({
				session,
				startTime,
				endTime,
				projectId: projectIdForSession,
				note,
			});
			toast.success("Session updated");
			refetch();
			refreshFocusScores();
			setEditing(null);
		} catch (err) {
			toast.error(describeError(err, "Failed to update session"));
		}
	};

	const handleDelete = async (sessionId: string) => {
		try {
			await deleteSession.mutateAsync(sessionId);
			toast.success("Session deleted");
			refetch();
			refreshFocusScores();
		} catch (err) {
			toast.error(describeError(err, "Failed to delete session"));
		}
		setConfirming(null);
	};

	const plannedHours = planned.get(weekOf);
	const commitCount = project.githubRepo ? commits.get(weekOf) : undefined;
	const foot: string[] = [];
	if (plannedHours !== undefined) foot.push(`Planned ${Math.round(plannedHours * 10) / 10} h`);
	if (commitCount !== undefined) foot.push(`${commitCount} commit${commitCount === 1 ? "" : "s"}`);
	const timer = running ?? counted;
	if (timer && isCurrent) {
		const since =
			isoOfTimestamp(timer.since) === todayIso
				? clock(timer.since)
				: describeWhen(timer.since, clock);
		foot.push(`Timer running${running ? "" : ` on ${counted?.on}`} since ${since}`);
	}

	const addHours = (day: DayModel) => (
		<button
			type="button"
			// Which of a folded weekend's two days it is, is asked by showing both.
			onClick={() => (day.folded ? toggle(day) : startAdding(day.date))}
			aria-label={`Add hours on ${day.name} ${day.number}`}
			className={ACTION}
		>
			<Plus className="w-3 h-3" aria-hidden="true" />
			Add hours
		</button>
	);
	const bookTimeOff = (day: DayModel, plusOnPhone = false) => (
		<button
			type="button"
			data-booking=""
			onClick={() => onBookTimeOff?.(day.date)}
			aria-label={`Book time off on ${day.name} ${day.number}`}
			className={cn(
				ACTION,
				plusOnPhone && "@max-[560px]/content:w-6 @max-[560px]/content:justify-center",
			)}
		>
			<Plus className="w-3 h-3" aria-hidden="true" />
			<span className={plusOnPhone ? "@max-[560px]/content:hidden" : undefined}>Book time off</span>
		</button>
	);

	const noSessionsAtAll = (sessions?.length ?? 0) === 0 && !running;

	return (
		<Panel role="region" aria-label="Days" padding="px-6 py-[22px]">
			<div className="flex items-baseline gap-x-3 gap-y-2 flex-wrap">
				<h2 className={LABEL}>
					Days{" "}
					<span className={SUB}>
						{weekRange(weekOf)} · {weekNumber(weekOf)}
					</span>
				</h2>
				<div className="ml-auto flex items-center gap-2 text-xs text-muted-foreground">
					{!isCurrent && (
						<button type="button" onClick={() => onWeekChange(thisMonday)} className={LINKISH}>
							Today
						</button>
					)}
					<span className="inline-flex items-center gap-1">
						<button
							type="button"
							onClick={() => onWeekChange(addIsoDays(weekOf, -7))}
							aria-label="Previous week"
							className={NAV_BUTTON}
						>
							<ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
						</button>
						<button
							type="button"
							onClick={() => onWeekChange(addIsoDays(weekOf, 7))}
							aria-label="Next week"
							className={NAV_BUTTON}
						>
							<ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
						</button>
					</span>
				</div>
			</div>

			<div className="mt-3" ref={listRef}>
				{days.map((day) => {
					const hasSessions = day.sessions.length > 0 || day.live;
					const canAdd = takesHours(day.date);
					// A day off belongs on the project whose contract counts the day.
					const canBook =
						day.bookable &&
						onBookTimeOff !== undefined &&
						!managed &&
						!countingProject(project, allProjects ?? [], day.date);
					const elsewhere = day.elsewhere >= 0.05;
					const expandable = hasSessions || canAdd || elsewhere;
					const opened = expandable && isOpen(day.date);
					const closed = day.date < todayIso;
					const count = day.sessions.length;
					// A day off with figures of its own has no room for its name beside them on a phone.
					const offBelow = day.off && (day.worked > 0 || (day.expected ?? 0) > 0);
					const mid = day.off ? (
						<>
							{/* The kind never gives way: under 560 px only the note, or a holiday's
							    name, takes the ellipsis, so "Vacation" and "Change" stay in view. */}
							<span className={cn(TINT_PILL, TINT[day.off.kind], "min-w-0")}>
								<span className={day.off.kind === "holiday" ? "min-w-0 truncate" : "shrink-0"}>
									{day.off.label}
								</span>
								{day.off.note && (
									<>
										{" "}
										<span className="min-w-0 truncate">· {day.off.note}</span>
									</>
								)}
							</span>
							{day.off.absence && !managed && (
								<button
									type="button"
									data-booking=""
									onClick={() => day.off?.absence && onChangeAbsence(day.date, day.off.absence)}
									className={cn(LINKISH, "relative z-10 shrink-0")}
								>
									Change
								</button>
							)}
							{day.live && <span className="shrink-0">running</span>}
						</>
					) : hasSessions || elsewhere ? (
						<span className="min-w-0 truncate">
							{/* Beside a contract's figures a phone has no room for it; the row opens on them. */}
							<span className={cn(day.expected !== undefined && "@max-[420px]/content:sr-only")}>
								{[
									count > 0 && `${count} session${count === 1 ? "" : "s"}`,
									elsewhere && `${hours1(day.elsewhere)} h elsewhere`,
								]
									.filter(Boolean)
									.join(" · ")}
								{(count > 0 || elsewhere) && day.live ? " · " : ""}
							</span>
							{day.live ? "running" : ""}
						</span>
					) : null;

					const name = (
						<span
							className={cn(
								"text-[13.5px] font-bold flex flex-wrap items-center gap-x-2 gap-y-1 whitespace-nowrap",
								day.isToday ? "text-accent-ink" : "text-foreground",
							)}
						>
							{day.name}{" "}
							<span className="text-muted-foreground font-mono font-bold">{day.number}</span>
							{day.isToday && " "}
							{day.isToday && (
								<span className="text-[10px] px-2 py-px rounded-full bg-accent text-accent-foreground tracking-[0.06em] whitespace-nowrap">
									today
								</span>
							)}
						</span>
					);
					const row = (
						<div
							data-day={day.date}
							className={cn(
								ROW,
								"relative group/day",
								expandable && "hover:bg-secondary",
								day.isToday && "bg-accent/20",
							)}
						>
							{expandable ? (
								<button
									type="button"
									aria-expanded={opened}
									onClick={() => toggle(day)}
									className={TOGGLE}
								>
									{name}
								</button>
							) : (
								name
							)}
							<div
								className={cn(
									"text-[12.5px] text-muted-foreground font-medium flex gap-2 items-center min-w-0 flex-wrap @max-[560px]/content:flex-nowrap @max-[560px]/content:overflow-x-clip @max-[560px]/content:whitespace-nowrap",
									// A day off keeps its name whole and wraps; sessions give way on the line.
									!day.off && "flex-nowrap",
									offBelow && "@max-[560px]/content:row-start-2 @max-[560px]/content:col-span-full",
								)}
							>
								{mid}
								{!opened && !day.off && (canAdd || canBook) && (
									// On a hover device they wait for the row's hover or their own focus; by
									// keyboard they come after the day's toggle. Their box is 24 px tall
									// without growing the row (the negative margin; the cell clips x alone).
									// A phone has no room for the words: there a day up to today opens on
									// them, and one still to come, which has only time off, keeps its "+".
									<span
										className={cn(
											"ml-auto -my-1.5 flex gap-3 [@media(hover:hover)]:opacity-0 group-hover/day:opacity-100 focus-within:opacity-100 transition-opacity",
											canAdd && "@max-[560px]/content:hidden",
										)}
									>
										{canAdd && addHours(day)}
										{/* Beside its sessions a row has room for one of the two. */}
										{canBook &&
											!(canAdd && (hasSessions || elsewhere)) &&
											bookTimeOff(day, !canAdd)}
									</span>
								)}
							</div>
							<div className="col-start-3 row-start-1 text-[13.5px] font-bold text-foreground whitespace-nowrap flex gap-2 items-center font-mono">
								<Figure day={day} closed={closed} />
								<span
									className={cn(
										"text-muted-foreground w-3.5 text-center transition-transform",
										opened && "rotate-90",
										!expandable && "invisible",
									)}
									aria-hidden="true"
								>
									›
								</span>
							</div>
						</div>
					);

					return (
						<div key={day.date} className="border-b border-border last:border-b-0">
							{row}
							{opened && (
								<div className="pl-[130px] @max-[560px]/content:pl-2 pr-1.5 pb-2.5 pt-0.5">
									{day.sessions.map((session) =>
										editing === session.id ? (
											<div key={session.id} className="py-1">
												<SessionEditForm
													session={session}
													projects={(allProjects ?? []).map((p) => ({
														id: p.id,
														name: p.name,
														organisation: p.organisation?.name,
													}))}
													onSave={handleSave}
													onCancel={() => setEditing(null)}
												/>
											</div>
										) : (
											<div key={session.id}>
												<div className="group grid grid-cols-[auto_minmax(0,1fr)_auto] gap-3 @max-[560px]/content:gap-2 items-center px-3 py-1.5 rounded-xl text-[13px] hover:bg-secondary">
													<span className="text-[12.5px] font-bold font-mono text-foreground">
														{clock(session.startTime)} → {clock(session.endTime)}
													</span>
													<span className="@container text-muted-foreground font-medium truncate flex gap-1.5 items-center min-w-0">
														{session.note && <span className="truncate">{session.note}</span>}
														{session.note && project.organisation && (
															<span className="text-[10.5px] font-medium text-muted-foreground min-w-0 truncate">
																{project.organisation.name} can read this note
															</span>
														)}
														{session.enteredBy && (
															<span
																className="text-[10.5px] font-medium text-muted-foreground shrink-0 whitespace-nowrap"
																title="Entered by an organisation admin or manager; it is in the audit log"
															>
																entered for you
															</span>
														)}
														{session.tags.map((tag) => (
															<span
																key={tag}
																className="text-[10.5px] font-bold px-2 rounded-full bg-secondary text-tint-vacation-ink"
															>
																#{tag}
															</span>
														))}
														{focusByBeat.has(session.id) && (
															<span
																className="text-[10.5px] font-bold text-muted-foreground bg-tint-other rounded-full px-1.5 shrink-0 @max-[37px]:hidden"
																title="Focus score"
															>
																◦ {Math.round(focusByBeat.get(session.id) ?? 0)}
															</span>
														)}
													</span>
													<span className="text-[12.5px] font-bold font-mono text-foreground flex items-center gap-2.5">
														{billing && (
															<span className="font-body">
																<BillableSwitch
																	beatId={session.id}
																	entryLabel={`${day.name} ${day.number}, ${clock(session.startTime)}`}
																	{...entryBillable(
																		session,
																		billing.billing,
																		billing.overrides,
																		tz,
																	)}
																/>
															</span>
														)}
														{hoursMinutes(session.duration)}
														{confirming === session.id ? (
															<span className="inline-flex items-center gap-1">
																<Button
																	type="button"
																	variant="destructive"
																	size="sm"
																	className="h-6 px-2 text-[11px]"
																	disabled={deleteSession.isPending}
																	onClick={() => handleDelete(session.id)}
																>
																	Delete
																</Button>
																<Button
																	type="button"
																	variant="ghost"
																	size="sm"
																	className="h-6 px-2 text-[11px]"
																	onClick={() => setConfirming(null)}
																>
																	Cancel
																</Button>
															</span>
														) : (
															// Hidden until hover only where there is hover: a phone shows them.
															<span className="inline-flex gap-0.5 [@media(hover:hover)]:opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity">
																<button
																	type="button"
																	onClick={() => setEditing(session.id)}
																	aria-label="Edit session"
																	className={OP}
																>
																	<Pencil className="w-3 h-3" aria-hidden="true" />
																</button>
																<button
																	type="button"
																	onClick={() => setConfirming(session.id)}
																	aria-label="Delete session"
																	className={cn(OP, "hover:text-destructive")}
																>
																	<Trash2 className="w-3 h-3" aria-hidden="true" />
																</button>
															</span>
														)}
													</span>
												</div>
												<SessionNotes
													notes={assistantNotes.get(session.id)}
													time={clock}
													className="pl-3 pb-1"
												/>
											</div>
										),
									)}
									{day.live && running && (
										<div className="grid grid-cols-[auto_minmax(0,1fr)_auto] gap-3 @max-[560px]/content:gap-2 items-center px-3 py-1.5 rounded-xl text-[13px]">
											<span className="text-[12.5px] font-bold font-mono text-foreground">
												{clock(running.since)} → now
											</span>
											<span className="text-muted-foreground font-medium truncate" />
											<span className="text-[12.5px] font-bold font-mono text-accent-ink flex items-center gap-2.5">
												<span className={LIVE_DOT} aria-hidden="true" />
												{hoursMinutes(
													Math.max(0, now - parseUtcIso(running.since).getTime()) / 60_000,
												)}
											</span>
										</div>
									)}
									{elsewhere && (
										<div className="flex justify-between gap-3 px-3 py-1.5 text-[13px] text-muted-foreground">
											<span className="font-medium min-w-0">
												On other {project.organisation?.name} projects
											</span>
											<span className="shrink-0 whitespace-nowrap text-[12.5px] font-bold font-mono text-foreground">
												{hoursMinutes(day.elsewhere * 60)}
											</span>
										</div>
									)}
									{adding === day.date ? (
										<div className="pt-1.5">
											<LogSessionForm
												projectId={project.id}
												day={day.date}
												inPanel
												onClose={() => stopAdding(day.date)}
												onSaved={refreshFocusScores}
											/>
										</div>
									) : (
										(canAdd || canBook) && (
											<div className="flex flex-wrap gap-x-4 px-3 pt-1">
												{canAdd && addHours(day)}
												{canBook && bookTimeOff(day)}
											</div>
										)
									)}
								</div>
							)}
						</div>
					);
				})}
			</div>

			{noSessionsAtAll && (
				<p className="mt-3 px-3 text-[13px] text-muted-foreground">
					No sessions yet. Start the timer and the first one is here.
				</p>
			)}

			{foot.length > 0 && (
				<div className="text-[12.5px] px-3 pt-2.5 flex gap-4 flex-wrap font-medium text-muted-foreground">
					{foot.map((item) => (
						<span key={item}>{item}</span>
					))}
				</div>
			)}
		</Panel>
	);
}
