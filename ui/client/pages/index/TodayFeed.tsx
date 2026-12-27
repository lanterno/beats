/**
 * TodayFeed Component
 * Today's sessions listed compactly, with collapsible yesterday/earlier sections.
 */

import { ChevronDown, Clock, Trash2, X } from "lucide-react";
import { Fragment, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";
import { type AssistantNote, SessionNotes, useSessionNotes } from "@/entities/assistant-note";
import { useFocusScores } from "@/entities/intelligence";
import { ProjectPicker, useProjects, visibleProjects } from "@/entities/project";
import type { Session } from "@/entities/session";
import {
	useDeleteSession,
	useGaps,
	useThisWeekSessions,
	useTodaySessions,
	useYesterdaySessions,
} from "@/entities/session";
import { useTimerControls } from "@/features/timer";
import { describeError, type FocusScore, type Gap } from "@/shared/api";
import {
	addIsoDays,
	cn,
	formatDuration,
	formatShortDate,
	formatTime,
	parseUtcIso,
	toIsoDate,
	useToday,
} from "@/shared/lib";
import { Button, EmptyState, Panel } from "@/shared/ui";

const LABEL = "font-body text-[10.5px] font-bold uppercase tracking-[0.14em]";

/** Edit-style round control, as on the project page's session rows. */
const OP =
	"grid place-items-center w-6 h-6 rounded-full text-muted-foreground hover:bg-sidebar-accent hover:text-foreground transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";

// Leaf for a focused session, persimmon for a scattered one, the muted ink
// between. There is no warning token: the middle band used to name one and
// drew no dot at all.
function focusColor(score: number): string {
	if (score >= 70) return "var(--color-success)";
	if (score >= 40) return "var(--color-muted-foreground)";
	return "var(--color-destructive)";
}

/** The local day a session counts on: the one it started on. */
const dayOf = (session: Session) => toIsoDate(parseUtcIso(session.startTime));

/** A session whose project has no colour. */
const NO_COLOR = "var(--color-muted-foreground)";

// The projects index's pill group on the sky: the panel is its ground, and
// the chosen pill sits on the heavier wash in ink.
const SKY_GROUP = "bg-sidebar shadow-soft p-1";
const PILL =
	"inline-flex items-center gap-1.5 rounded-full font-bold transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";
const PILL_ON = "bg-sidebar-accent text-foreground";
const PILL_OFF = "text-muted-foreground hover:text-foreground hover:bg-secondary";

/** What a session row needs of its project; archived projects included, so a row never reads "Unknown". */
interface ProjectInfo {
	name: string;
	color: string;
	archived: boolean;
	/** Set when an organisation owns the project (docs/organisations.md). */
	organisation?: { id: string; name: string; logoUrl?: string };
}

/** The `?owner=` scope: every project, the personal ones, or one organisation's. */
type OwnerScope = "all" | "personal" | { organisationId: string };

function ownerScopeFromParam(
	raw: string | null,
	organisations: ReadonlyArray<{ id: string }>,
): OwnerScope {
	if (raw === "personal") return "personal";
	if (raw && organisations.some((o) => o.id === raw)) return { organisationId: raw };
	return "all";
}

function inOwnerScope(info: ProjectInfo | undefined, scope: OwnerScope): boolean {
	if (scope === "all") return true;
	if (scope === "personal") return !info?.organisation;
	return info?.organisation?.id === scope.organisationId;
}

function SessionRow({
	session,
	projectName,
	projectColor,
	projectId,
	projectArchived,
	organisationName,
	focusScore,
	assistantNotes,
	onDelete,
	deleting,
}: {
	session: Session;
	projectName: string;
	projectColor: string;
	projectId: string;
	projectArchived?: boolean;
	/** The organisation that owns the project, which can read the entry's note. */
	organisationName?: string;
	focusScore?: FocusScore;
	/** What assistants wrote on it, shown apart from the session's own note. */
	assistantNotes?: AssistantNote[];
	onDelete?: (sessionId: string) => void;
	deleting?: boolean;
}) {
	const navigate = useNavigate();
	const [confirming, setConfirming] = useState(false);
	const day = dayOf(session);

	return (
		<div>
			<div className="group w-full flex flex-col px-3 py-1.5 hover:bg-secondary rounded-xl transition-colors">
				<div
					className={cn(
						"flex items-center gap-2",
						// The question takes a line of its own on a phone.
						confirming && "flex-wrap justify-end sm:flex-nowrap",
					)}
				>
					<button
						type="button"
						// The project page opens that week, with the day unfolded.
						onClick={() => navigate(`/project/${projectId}?week=${day}`, { state: { day } })}
						className={cn(
							"flex items-center gap-2 flex-1 min-w-0 text-left rounded-lg focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
							confirming && "basis-full sm:basis-0",
						)}
					>
						<div
							className="w-2 h-2 rounded-full shrink-0"
							style={{ backgroundColor: projectColor }}
						/>
						{/* On a phone the times go under the name: beside it they left it one letter. */}
						<span className="flex flex-1 flex-col min-w-0 sm:flex-row sm:items-center sm:gap-2">
							<span className="flex items-center gap-2 min-w-0 sm:flex-1">
								<span
									className="text-[13px] font-bold text-foreground truncate sm:flex-1 min-w-0"
									title={projectName}
								>
									{projectName}
								</span>
								{projectArchived && (
									<span
										className="text-[9px] font-bold uppercase tracking-wider px-1.5 py-px rounded-full bg-secondary text-muted-foreground shrink-0"
										title="This project is archived"
									>
										Archived
									</span>
								)}
							</span>
							<span className="text-xs font-mono font-bold text-muted-foreground whitespace-nowrap shrink-0">
								{formatTime(session.startTime)} → {formatTime(session.endTime)}
							</span>
						</span>
						{focusScore && (
							<div
								className="w-1.5 h-1.5 rounded-full shrink-0"
								style={{ backgroundColor: focusColor(focusScore.score) }}
								title={`Focus: ${focusScore.score}`}
							/>
						)}
						<span className="text-[12.5px] font-mono font-bold text-foreground min-w-14 whitespace-nowrap text-right shrink-0">
							{session.duration > 0 ? formatDuration(session.duration) : "—"}
						</span>
					</button>
					{onDelete &&
						(confirming ? (
							<div className="flex items-center gap-1 shrink-0">
								<Button
									type="button"
									variant="destructive"
									size="sm"
									className="h-6 px-2 text-[11px]"
									onClick={() => onDelete(session.id)}
									disabled={deleting}
								>
									Delete
								</Button>
								<Button
									type="button"
									variant="ghost"
									size="sm"
									className="h-6 px-2 text-[11px]"
									onClick={() => setConfirming(false)}
								>
									Cancel
								</Button>
							</div>
						) : (
							<button
								type="button"
								onClick={() => setConfirming(true)}
								aria-label="Delete session"
								// Hidden until hover only where there is hover: a phone shows it.
								className={`${OP} shrink-0 [@media(hover:hover)]:opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity`}
							>
								<Trash2 className="w-3.5 h-3.5" />
							</button>
						))}
				</div>
				{(session.note || session.tags.length > 0 || session.enteredBy) && (
					<div className="flex items-center gap-1.5 ml-4 mt-0.5">
						{session.note && (
							<span className="text-[11.5px] font-medium text-muted-foreground truncate">
								{session.note}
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
						{session.note && organisationName && (
							<span className="text-[10.5px] font-medium text-muted-foreground shrink-0 whitespace-nowrap">
								{organisationName} can read this note
							</span>
						)}
						{session.tags.map((tag) => (
							<span
								key={tag}
								className="text-[10.5px] font-bold px-2 rounded-full bg-secondary text-tint-vacation-ink"
							>
								{tag}
							</span>
						))}
					</div>
				)}
			</div>
			<SessionNotes notes={assistantNotes} className="ml-5 pb-1" />
		</div>
	);
}

function GapRow({ gap }: { gap: Gap }) {
	return (
		<div className="flex items-center gap-2 px-3 py-1">
			<div className="w-2 h-2 rounded-full shrink-0 bg-muted" />
			<span className="text-xs font-medium text-muted-foreground italic flex-1">Untracked</span>
			<span className="text-xs font-mono font-bold text-muted-foreground shrink-0">
				{formatTime(gap.start)} → {formatTime(gap.end)}
			</span>
			<span className="text-xs font-mono font-bold text-muted-foreground min-w-14 whitespace-nowrap text-right shrink-0">
				{formatDuration(gap.duration_minutes)}
			</span>
		</div>
	);
}

/**
 * Merge today's sessions and gaps into a single timeline sorted by start time.
 */
function buildTimeline(
	sessions: Session[],
	gaps: Gap[],
): Array<{ type: "session" | "gap"; data: Session | Gap }> {
	const items: Array<{ type: "session" | "gap"; data: Session | Gap; time: number }> = [];
	for (const s of sessions) {
		items.push({ type: "session", data: s, time: new Date(s.startTime).getTime() });
	}
	for (const g of gaps) {
		items.push({ type: "gap", data: g, time: new Date(g.start).getTime() });
	}
	items.sort((a, b) => a.time - b.time);
	return items.map(({ type, data }) => ({ type, data }));
}

function SessionGroup({
	label,
	sessions,
	totalMinutes,
	projectMap,
	defaultOpen,
	severalDays = false,
	focusScoreMap,
	assistantNotes,
	onDelete,
	deleting,
}: {
	label: string;
	sessions: Session[];
	totalMinutes: number;
	projectMap: Map<string, ProjectInfo>;
	defaultOpen: boolean;
	/** Names each day over its sessions, which come newest first. */
	severalDays?: boolean;
	focusScoreMap?: Map<string, FocusScore>;
	assistantNotes: ReadonlyMap<string, AssistantNote[]>;
	onDelete?: (sessionId: string) => void;
	deleting?: boolean;
}) {
	const [open, setOpen] = useState(defaultOpen);

	if (sessions.length === 0) return null;

	return (
		<div>
			<button
				type="button"
				onClick={() => setOpen(!open)}
				className="w-full flex items-center gap-2 px-3 py-1.5 text-left hover:bg-secondary rounded-xl transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
			>
				<ChevronDown
					className={cn(
						"w-3 h-3 text-muted-foreground transition-transform duration-150",
						!open && "-rotate-90",
					)}
				/>
				<span className={`${LABEL} text-muted-foreground`}>{label}</span>
				<span className="text-xs font-medium text-muted-foreground">
					— {sessions.length} session{sessions.length !== 1 ? "s" : ""}
				</span>
				<span className="ml-auto text-xs font-mono font-bold text-muted-foreground">
					{formatDuration(totalMinutes)}
				</span>
			</button>
			{open && (
				<div className="mt-0.5">
					{sessions.map((session, i) => {
						const info = projectMap.get(session.projectId);
						const day = dayOf(session);
						return (
							<Fragment key={session.id}>
								{severalDays && (i === 0 || day !== dayOf(sessions[i - 1])) && (
									<h3 className="px-3 pt-2 pb-0.5 font-body text-xs font-bold text-muted-foreground">
										{formatShortDate(day)}
									</h3>
								)}
								<SessionRow
									session={session}
									projectName={info?.name || "Unknown"}
									projectColor={info?.color || NO_COLOR}
									projectId={session.projectId}
									projectArchived={info?.archived}
									organisationName={info?.organisation?.name}
									focusScore={focusScoreMap?.get(session.id)}
									assistantNotes={assistantNotes.get(session.id)}
									onDelete={onDelete}
									deleting={deleting}
								/>
							</Fragment>
						);
					})}
				</div>
			)}
		</div>
	);
}

export function TodayFeed() {
	const timer = useTimerControls();
	const { data: todaySessions } = useTodaySessions();
	const { data: yesterday } = useYesterdaySessions();
	const { data: weekSessions } = useThisWeekSessions();
	const { data: projects } = useProjects();
	const { data: focusScores } = useFocusScores();
	const { data: gaps } = useGaps();
	const deleteSession = useDeleteSession();
	// All three: today's reach past the week on a Sunday, with a session set for tomorrow, and
	// on a Monday yesterday's are the week's before.
	const assistantNotes = useSessionNotes(
		[...(todaySessions ?? []), ...(yesterday ?? []), ...(weekSessions ?? [])].map((s) => s.id),
	);

	const handleDelete = (sessionId: string) => {
		deleteSession.mutate(sessionId, {
			onSuccess: () => toast.success("Session deleted"),
			onError: (err) => toast.error(describeError(err, "Failed to delete session")),
		});
	};

	// Map includes archived projects so a session whose project got archived
	// keeps rendering its name (with an "Archived" chip via SessionRow) instead
	// of falling through to "Unknown".
	const projectMap = new Map<string, ProjectInfo>(
		(projects || []).map((p) => [
			p.id,
			{ name: p.name, color: p.color, archived: p.archived, organisation: p.organisation },
		]),
	);
	const focusScoreMap = new Map((focusScores ?? []).map((f) => [f.beat_id, f]));

	// Per-project scope toggle (P2.4) — useful when a user wants to see only
	// one project's day at a glance. Default null = all projects.
	const [filterProjectId, setFilterProjectId] = useState<string | null>(null);
	const pickerProjects = useMemo(() => visibleProjects(projects), [projects]);

	// The owner scope — Everything · Personal · <each organisation> — over
	// the one timeline (docs/organisations.md, rule 1), kept in the
	// URL as `?owner=personal|<organisation id>`; absent is everything. It
	// composes with the project picker.
	const [searchParams, setSearchParams] = useSearchParams();
	const organisations = useMemo(() => {
		const byId = new Map<string, { id: string; name: string }>();
		for (const p of pickerProjects) {
			if (p.organisation && !byId.has(p.organisation.id)) {
				byId.set(p.organisation.id, { id: p.organisation.id, name: p.organisation.name });
			}
		}
		return [...byId.values()];
	}, [pickerProjects]);
	const ownerScope = ownerScopeFromParam(searchParams.get("owner"), organisations);
	const setOwnerScope = (param: string | null) => {
		const next = new URLSearchParams(searchParams);
		if (param === null) next.delete("owner");
		else next.set("owner", param);
		setSearchParams(next, { replace: true });
	};

	const scopeToFilter = <T extends { projectId: string }>(list: T[]): T[] =>
		list.filter(
			(s) =>
				(!filterProjectId || s.projectId === filterProjectId) &&
				inOwnerScope(projectMap.get(s.projectId), ownerScope),
		);

	const yesterdaySessions = scopeToFilter(yesterday || []);
	const yesterdayIso = addIsoDays(useToday(), -1);
	const earlierSessions = scopeToFilter(
		(weekSessions || []).filter((s) => dayOf(s) < yesterdayIso),
	);

	const filteredTodaySessions = scopeToFilter(todaySessions || []);
	const todayTotal = filteredTodaySessions.reduce((sum, s) => sum + s.duration, 0);
	const avgFocus =
		focusScores && focusScores.length > 0
			? Math.round(focusScores.reduce((sum, f) => sum + f.score, 0) / focusScores.length)
			: null;
	const yesterdayTotal = yesterdaySessions.reduce((sum, s) => sum + s.duration, 0);
	const earlierTotal = earlierSessions.reduce((sum, s) => sum + s.duration, 0);

	const todayList = filteredTodaySessions;

	return (
		<div>
			<div className="flex items-center gap-2 mb-3">
				<h2 className={`flex items-center gap-2 px-2 ${LABEL} text-foreground`}>
					<Clock className="w-3.5 h-3.5 text-muted-foreground" />
					Activity
				</h2>
				<div className="ml-auto flex items-center gap-1 w-44">
					<ProjectPicker
						projects={pickerProjects}
						value={filterProjectId}
						onChange={setFilterProjectId}
						compact
						triggerPlaceholder="All projects"
						ariaLabel="Filter activity by project"
					/>
					{filterProjectId && (
						<button
							type="button"
							onClick={() => setFilterProjectId(null)}
							aria-label="Clear project filter"
							title="Show all projects"
							className="grid place-items-center w-7 h-7 shrink-0 rounded-full bg-sidebar text-foreground hover:bg-card transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
						>
							<X className="w-3.5 h-3.5" />
						</button>
					)}
				</div>
			</div>

			{organisations.length > 0 && (
				// biome-ignore lint/a11y/useSemanticElements: <fieldset> is the rule's suggestion, but these are filter pills rather than form controls, and fieldset's UA min-inline-size breaks the flex row. role="group" with an accessible name is the correct ARIA here.
				<div
					className={cn(
						"flex flex-wrap w-fit max-w-full items-center gap-1 rounded-full mb-3",
						SKY_GROUP,
					)}
					role="group"
					aria-label="Filter activity by owner"
				>
					<button
						type="button"
						onClick={() => setOwnerScope(null)}
						aria-pressed={ownerScope === "all"}
						className={cn(PILL, "px-3 py-1 text-xs", ownerScope === "all" ? PILL_ON : PILL_OFF)}
					>
						Everything
					</button>
					<button
						type="button"
						onClick={() => setOwnerScope("personal")}
						aria-pressed={ownerScope === "personal"}
						className={cn(
							PILL,
							"px-3 py-1 text-xs",
							ownerScope === "personal" ? PILL_ON : PILL_OFF,
						)}
					>
						Personal
					</button>
					{organisations.map((org) => {
						const on =
							ownerScope !== "all" &&
							ownerScope !== "personal" &&
							ownerScope.organisationId === org.id;
						return (
							<button
								key={org.id}
								type="button"
								onClick={() => setOwnerScope(org.id)}
								aria-pressed={on}
								className={cn(PILL, "px-3 py-1 text-xs", on ? PILL_ON : PILL_OFF)}
							>
								{org.name}
							</button>
						);
					})}
				</div>
			)}

			<Panel padding="px-3 py-3">
				{/* Today section — always open */}
				<div className="pb-1">
					<div className="flex items-center gap-2 px-3 py-1 mb-0.5">
						<span className={`${LABEL} text-accent-ink`}>Today</span>
						{todayList.length > 0 && (
							<span className="text-xs font-medium text-muted-foreground">
								— {todayList.length} session{todayList.length !== 1 ? "s" : ""}
							</span>
						)}
						{avgFocus !== null && (
							<span className="text-xs font-medium text-muted-foreground">Focus: {avgFocus}</span>
						)}
						<span className="ml-auto text-sm font-mono font-extrabold text-foreground">
							{todayTotal > 0 ? formatDuration(todayTotal) : "0m"}
						</span>
					</div>

					{todayList.length > 0 ? (
						buildTimeline(todayList, gaps ?? []).map((item) => {
							if (item.type === "gap") {
								const gap = item.data as Gap;
								return <GapRow key={`gap-${gap.start}`} gap={gap} />;
							}
							const session = item.data as Session;
							const info = projectMap.get(session.projectId);
							return (
								<SessionRow
									key={session.id}
									session={session}
									projectName={info?.name || "Unknown"}
									projectColor={info?.color || NO_COLOR}
									projectId={session.projectId}
									projectArchived={info?.archived}
									organisationName={info?.organisation?.name}
									focusScore={focusScoreMap.get(session.id)}
									assistantNotes={assistantNotes.get(session.id)}
									onDelete={handleDelete}
									deleting={deleteSession.isPending}
								/>
							);
						})
					) : (
						<div className="px-3 py-2">
							<EmptyState
								variant="clock"
								message={
									timer?.runningProjectId
										? "The clock is running. The session shows here once you stop it."
										: "No sessions yet. Start the timer to begin tracking."
								}
							/>
						</div>
					)}
				</div>

				{/* Yesterday + Earlier — collapsible */}
				{(yesterdaySessions.length > 0 || earlierSessions.length > 0) && (
					<div className="border-t border-border pt-1.5">
						<SessionGroup
							label="Yesterday"
							sessions={yesterdaySessions}
							totalMinutes={yesterdayTotal}
							projectMap={projectMap}
							assistantNotes={assistantNotes}
							defaultOpen={false}
							onDelete={handleDelete}
							deleting={deleteSession.isPending}
						/>
						<SessionGroup
							label="Earlier this week"
							severalDays
							sessions={earlierSessions}
							totalMinutes={earlierTotal}
							projectMap={projectMap}
							assistantNotes={assistantNotes}
							defaultOpen={false}
							onDelete={handleDelete}
							deleting={deleteSession.isPending}
						/>
					</div>
				)}
			</Panel>
		</div>
	);
}
