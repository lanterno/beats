/**
 * Projects index page — `/projects`. Gives projects a home: a sortable,
 * searchable table on desktop and a card list on mobile, backed by the
 * P3.0 aggregation endpoint so it loads in one round-trip regardless of
 * project count.
 *
 * What it shows:
 * - Columns: color+name, category, integrations icons, weekly progress,
 *   last tracked.
 * - Sortable column headers; search via the shared selector.
 * - Mobile breakpoint switches to a card list with the same data.
 * - Zero-state with the New Project CTA when there are no visible projects.
 */
import { ArchiveRestore, GitBranch, Layers, Loader2, Plus, Search, Zap } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";
import { OrganisationMark } from "@/entities/organisation";
import {
	BalanceChip,
	extractCategories,
	filterAndRankProjects,
	NewProjectDialog,
	type Project,
	type ProjectWithDuration,
	useArchivedProjects,
	useProjects,
	useUnarchiveProject,
	visibleProjects,
	weekGoalView,
} from "@/entities/project";
import { ProjectTimerButton, useTimerControls } from "@/features/timer";
import { describeError } from "@/shared/api";
import { cn, formatDuration } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";

/** The mockup's `.lbl`, at the ledger's header size. */
const LABEL = "font-body text-[10px] font-bold uppercase tracking-[0.14em] text-muted-foreground";
/** `.linkish` — a small bold action in the accent's ink. */
const LINKISH =
	"inline-flex items-center gap-1.5 text-accent-ink text-xs font-bold hover:underline underline-offset-[3px] rounded-full disabled:opacity-50 focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";
/**
 * A group of pills on the sky: the panel is its ground, and the chosen pill
 * sits on the heavier wash in ink — the sidebar's active row, not the accent.
 */
const SKY_GROUP = "bg-sidebar shadow-soft p-1";
const PILL =
	"inline-flex items-center gap-1.5 rounded-full font-bold transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";
const PILL_ON = "bg-sidebar-accent text-foreground";
const PILL_OFF = "text-muted-foreground hover:text-foreground hover:bg-secondary";

type SortKey = "name" | "category" | "weekly" | "lastTracked";

interface SortState {
	key: SortKey;
	direction: "asc" | "desc";
}

const SORT_DEFAULTS: Record<SortKey, "asc" | "desc"> = {
	name: "asc",
	category: "asc",
	weekly: "desc",
	lastTracked: "desc",
};

function compareByKey(a: ProjectWithDuration, b: ProjectWithDuration, key: SortKey): number {
	switch (key) {
		case "name":
			return a.name.localeCompare(b.name);
		case "category":
			return (a.category ?? "").localeCompare(b.category ?? "");
		case "weekly":
			// By the figure the row shows.
			return weekGoalView(a).hours - weekGoalView(b).hours;
		case "lastTracked": {
			const aT = a.lastTrackedAt ? Date.parse(a.lastTrackedAt) : 0;
			const bT = b.lastTrackedAt ? Date.parse(b.lastTrackedAt) : 0;
			return aT - bT;
		}
	}
}

function applySort(list: ProjectWithDuration[], sort: SortState): ProjectWithDuration[] {
	const copy = [...list];
	copy.sort((a, b) => {
		const base = compareByKey(a, b, sort.key);
		return sort.direction === "asc" ? base : -base;
	});
	return copy;
}

function formatRelativeDays(iso: string | undefined): string {
	if (!iso) return "—";
	const ts = Date.parse(iso);
	if (Number.isNaN(ts)) return "—";
	const days = Math.floor((Date.now() - ts) / (24 * 60 * 60 * 1000));
	if (days <= 0) return "Today";
	if (days === 1) return "1 day ago";
	if (days < 30) return `${days} days ago`;
	const months = Math.floor(days / 30);
	if (months === 1) return "1 month ago";
	return `${months} months ago`;
}

interface FilteredListProps {
	projects: ProjectWithDuration[];
	query: string;
	sort: SortState;
	/** Pass-through to filterAndRankProjects — the archived tab needs this on
	 *  or its rows get stripped by the default visible-only filter. */
	showArchived?: boolean;
	/** Multi-select category filter from the URL chips. Empty = no filter. */
	selectedCategories?: Set<string>;
}

function deriveDisplayList({
	projects,
	query,
	sort,
	showArchived,
	selectedCategories,
}: FilteredListProps): ProjectWithDuration[] {
	const filtered = filterAndRankProjects(projects, query, {
		showArchived,
	}) as ProjectWithDuration[];
	const byCategory =
		selectedCategories && selectedCategories.size > 0
			? filtered.filter((p) => p.category && selectedCategories.has(p.category))
			: filtered;
	return applySort(byCategory, sort);
}

type Tab = "active" | "archived";

export default function ProjectsIndex() {
	const navigate = useNavigate();
	const [searchParams, setSearchParams] = useSearchParams();
	const [tab, setTab] = useState<Tab>("active");
	const [query, setQuery] = useState("");
	const [sort, setSort] = useState<SortState>({ key: "weekly", direction: "desc" });
	const [dialogOpen, setDialogOpen] = useState(false);

	const timerRuns = Boolean(useTimerControls()?.runningProjectId);
	const { data: activeProjects, isLoading: activeLoading } = useProjects({ timerRuns });
	// Archived projects are eager-loaded on first paint — the Archived count
	// badge on the tab and the cross-tab category chips both need to know
	// the archived set before the user opens that tab. The earlier comment
	// claimed lazy-on-open, which the implementation never matched.
	const { data: archivedProjects, isLoading: archivedLoading } = useArchivedProjects();

	const unarchive = useUnarchiveProject();
	const handleRestore = (projectId: string, projectName: string) => {
		unarchive.mutate(projectId, {
			onSuccess: () => toast.success(`Restored ${projectName}`),
			onError: (err) => toast.error(describeError(err, "Failed to restore project")),
		});
	};

	const visibleActive = useMemo(() => visibleProjects(activeProjects), [activeProjects]);
	const visibleArchived = useMemo(() => archivedProjects ?? [], [archivedProjects]);

	// Category chips draw from BOTH tabs so they look the same regardless of
	// which tab the user is viewing — a category that exists only on archived
	// projects still shows up.
	const allCategories = useMemo(
		() => extractCategories([...visibleActive, ...visibleArchived]),
		[visibleActive, visibleArchived],
	);

	const selectedCategories = useMemo(() => {
		const raw = searchParams.get("category") ?? "";
		const parts = raw
			.split(",")
			.map((c) => c.trim())
			.filter(Boolean);
		return new Set(parts);
	}, [searchParams]);

	const toggleCategory = (category: string) => {
		const next = new Set(selectedCategories);
		if (next.has(category)) next.delete(category);
		else next.add(category);
		const newParams = new URLSearchParams(searchParams);
		if (next.size === 0) newParams.delete("category");
		else newParams.set("category", [...next].join(","));
		setSearchParams(newParams, { replace: true });
	};

	const clearCategories = () => {
		const newParams = new URLSearchParams(searchParams);
		newParams.delete("category");
		setSearchParams(newParams, { replace: true });
	};

	const sourceList = tab === "active" ? visibleActive : visibleArchived;
	const sourceLoading = tab === "active" ? activeLoading : archivedLoading;

	const list = useMemo(
		() =>
			deriveDisplayList({
				projects: sourceList,
				query,
				sort,
				showArchived: tab === "archived",
				selectedCategories,
			}),
		[sourceList, query, sort, tab, selectedCategories],
	);

	const handleSort = (key: SortKey) => {
		setSort((current) =>
			current.key === key
				? { key, direction: current.direction === "asc" ? "desc" : "asc" }
				: { key, direction: SORT_DEFAULTS[key] },
		);
	};

	return (
		<div className="max-w-7xl mx-auto px-6 py-6 space-y-5">
			<header className="flex items-center gap-3">
				<Layers className="w-5 h-5 text-muted-foreground" />
				<h1 className="font-heading text-2xl font-extrabold tracking-[-0.02em] text-foreground">
					Projects
				</h1>
				<Button type="button" size="sm" className="ml-auto" onClick={() => setDialogOpen(true)}>
					<Plus className="w-3.5 h-3.5" />
					New project
				</Button>
			</header>

			<div
				className={cn("flex w-fit items-center gap-1 rounded-full", SKY_GROUP)}
				role="tablist"
				aria-label="Project status"
			>
				<TabButton
					label="Active"
					count={visibleActive.length}
					selected={tab === "active"}
					onSelect={() => setTab("active")}
				/>
				<TabButton
					label="Archived"
					count={visibleArchived.length}
					selected={tab === "archived"}
					onSelect={() => setTab("archived")}
				/>
			</div>

			<div className="relative max-w-md">
				<Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground pointer-events-none" />
				<input
					type="search"
					name="project-search"
					placeholder="Search projects…"
					value={query}
					onChange={(e) => setQuery(e.target.value)}
					aria-label="Search projects"
					// On the sky a wash would vanish, so the field is the panel
					// (the header chips' ground) — still borderless, the accent ring.
					className="w-full rounded-full bg-sidebar shadow-soft py-2 pl-9 pr-3 text-sm font-medium text-foreground placeholder:text-muted-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent"
				/>
			</div>

			{allCategories.length > 0 && (
				<CategoryChips
					categories={allCategories}
					selected={selectedCategories}
					onToggle={toggleCategory}
					onClear={clearCategories}
				/>
			)}

			{sourceLoading ? (
				<p className="text-sm text-muted-foreground">Loading projects…</p>
			) : list.length === 0 ? (
				<EmptyState
					tab={tab}
					hasAnyVisibleProjects={sourceList.length > 0}
					onCreate={() => setDialogOpen(true)}
				/>
			) : (
				<>
					<ProjectsTable
						list={list}
						sort={sort}
						onSort={handleSort}
						onNavigate={(id) => navigate(`/project/${id}`)}
						archivedView={tab === "archived"}
						onRestore={handleRestore}
						restoringId={unarchive.isPending ? unarchive.variables : undefined}
					/>
					<ProjectsCardList
						list={list}
						archivedView={tab === "archived"}
						onRestore={handleRestore}
						restoringId={unarchive.isPending ? unarchive.variables : undefined}
					/>
				</>
			)}

			<NewProjectDialog
				open={dialogOpen}
				onClose={() => setDialogOpen(false)}
				onCreated={(project) => navigate(`/project/${project.id}`)}
			/>
		</div>
	);
}

function CategoryChips({
	categories,
	selected,
	onToggle,
	onClear,
}: {
	categories: string[];
	selected: Set<string>;
	onToggle: (category: string) => void;
	onClear: () => void;
}) {
	return (
		// biome-ignore lint/a11y/useSemanticElements: <fieldset> is the rule's suggestion, but these group chart bars and filter chips rather than form controls, and fieldset's UA min-inline-size breaks the flex row. role="group" with an accessible name is the correct ARIA here.
		<div
			className={cn(
				"flex flex-wrap w-fit max-w-full items-center gap-1 rounded-[1.375rem]",
				SKY_GROUP,
			)}
			role="group"
			aria-label="Filter by category"
		>
			{categories.map((category) => {
				const isSelected = selected.has(category);
				return (
					<button
						key={category}
						type="button"
						onClick={() => onToggle(category)}
						aria-pressed={isSelected}
						className={cn(PILL, "px-3 py-1 text-xs", isSelected ? PILL_ON : PILL_OFF)}
					>
						{category}
					</button>
				);
			})}
			{selected.size > 0 && (
				<button type="button" onClick={onClear} className={cn(LINKISH, "px-2.5 py-1")}>
					Clear
				</button>
			)}
		</div>
	);
}

function TabButton({
	label,
	count,
	selected,
	onSelect,
}: {
	label: string;
	count: number;
	selected: boolean;
	onSelect: () => void;
}) {
	return (
		<button
			type="button"
			role="tab"
			aria-selected={selected}
			onClick={onSelect}
			className={cn(PILL, "px-3.5 py-1 text-[12.5px]", selected ? PILL_ON : PILL_OFF)}
		>
			{label}
			{/* On the selected tab's heavier wash the muted ink is 3.4:1 at dusk. */}
			<span
				className={cn(
					"font-mono text-[11px]",
					selected ? "text-foreground/80" : "text-muted-foreground",
				)}
			>
				{count}
			</span>
		</button>
	);
}

function EmptyState({
	tab,
	hasAnyVisibleProjects,
	onCreate,
}: {
	tab: Tab;
	hasAnyVisibleProjects: boolean;
	onCreate: () => void;
}) {
	return (
		<Panel padding="p-10" className="text-center">
			<Layers className="w-8 h-8 text-muted-foreground/40 mx-auto mb-3" />
			{hasAnyVisibleProjects ? (
				<p className="text-sm text-muted-foreground">No projects match your search.</p>
			) : tab === "archived" ? (
				<>
					<p className="text-sm font-bold text-foreground mb-1">No archived projects</p>
					<p className="text-xs text-muted-foreground">
						Archive a project from its Danger Zone to send it here. Sessions are preserved.
					</p>
				</>
			) : (
				<>
					<p className="text-sm font-bold text-foreground mb-1">No projects yet</p>
					<p className="text-xs text-muted-foreground mb-4">
						Create your first project to start tracking time.
					</p>
					{/* The header's New project is the page's one accent; this repeats it in the wash. */}
					<Button type="button" variant="secondary" onClick={onCreate}>
						<Plus className="w-3.5 h-3.5" />
						New project
					</Button>
				</>
			)}
		</Panel>
	);
}

interface ProjectsTableProps {
	list: ProjectWithDuration[];
	sort: SortState;
	onSort: (key: SortKey) => void;
	onNavigate: (projectId: string) => void;
	archivedView?: boolean;
	onRestore?: (projectId: string, projectName: string) => void;
	restoringId?: string;
}

function ProjectsTable({
	list,
	sort,
	onSort,
	onNavigate,
	archivedView,
	onRestore,
	restoringId,
}: ProjectsTableProps) {
	const timer = useTimerControls();
	return (
		// FF.13: switched to table-layout: fixed + an explicit <colgroup>.
		// Before this, the Project cell's `truncate` Tailwind class lived on an
		// inline <a> and applied `white-space: nowrap` without ever clipping
		// (truncate needs a block-level container). The Project column then
		// auto-sized to fit the full name+description on one line — ~1059px
		// of the ~1200px table width — leaving the other columns ~36px each.
		// "64 months ago" in a 36px column wrapped to ONE CHAR PER LINE,
		// producing 200-260px tall rows × 87 archived projects = a 20K-pixel
		// page. table-fixed honors the colgroup widths regardless of content,
		// and the Project content is now wrapped in a flex container whose
		// truncate actually clips.
		//
		// Archived view drops the Integrations + This week columns since both
		// are always em-dashes for archived projects (no recent activity, the
		// integration display is a navigation aid that belongs on Active).
		<Panel padding="px-4 py-2" className="hidden md:block overflow-x-auto">
			<table className="w-full text-sm table-fixed">
				<colgroup>
					{/* Project — flexible, eats whatever's left */}
					<col />
					<col style={{ width: "140px" }} />
					{/* Integrations: 128px so the "INTEGRATIONS" header fits one line at
					    the page's uppercase + letter-spacing-0.14em treatment + py-2 px-3
					    button padding. */}
					{!archivedView && <col style={{ width: "128px" }} />}
					{/* This week: "28.5/40h" and, on a day job, its balance chip. */}
					{!archivedView && <col style={{ width: "136px" }} />}
					<col style={{ width: "128px" }} />
					{archivedView && <col style={{ width: "96px" }} />}
				</colgroup>
				<thead className={LABEL}>
					<tr>
						<SortHeader label="Project" sortKey="name" current={sort} onSort={onSort} />
						<SortHeader label="Category" sortKey="category" current={sort} onSort={onSort} />
						{!archivedView && <th className="text-left px-3 py-2">Integrations</th>}
						{!archivedView && (
							<SortHeader
								label="This week"
								sortKey="weekly"
								current={sort}
								onSort={onSort}
								align="right"
							/>
						)}
						<SortHeader
							label="Last tracked"
							sortKey="lastTracked"
							current={sort}
							onSort={onSort}
							align="right"
						/>
						{archivedView && <th className="text-right px-3 py-2">Restore</th>}
					</tr>
				</thead>
				<tbody>
					{list.map((project) => (
						<tr
							key={project.id}
							className="border-t border-border hover:bg-secondary cursor-pointer"
							onClick={() => onNavigate(project.id)}
						>
							<td className="px-3 py-2 min-w-0">
								<div className="flex items-center gap-2 min-w-0">
									{!archivedView && (
										<ProjectTimerButton project={project} timer={timer} className="mr-1" />
									)}
									<span
										className="inline-block w-2 h-2 rounded-full shrink-0"
										style={{ backgroundColor: project.color }}
										aria-hidden="true"
									/>
									{/* Project name + optional description, both in one truncating
									    line. The outer block + flex with min-w-0 lets `truncate`
									    actually clip when the row is narrow. */}
									<Link
										to={`/project/${project.id}`}
										onClick={(e) => e.stopPropagation()}
										className="block truncate text-foreground font-bold hover:text-accent-ink min-w-0 shrink rounded focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
									>
										{project.name}
										{project.description && (
											<span className="text-xs font-medium text-muted-foreground hidden lg:inline">
												{" · "}
												{project.description}
											</span>
										)}
									</Link>
									{project.organisation && (
										<OrganisationMark
											name={project.organisation.name}
											logoUrl={project.organisation.logoUrl}
											className="shrink-0"
										/>
									)}
								</div>
							</td>
							<td className="px-3 py-2 font-medium text-muted-foreground truncate">
								{project.category ?? <span className="text-muted-foreground">—</span>}
							</td>
							{!archivedView && (
								<td className="px-3 py-2">
									<IntegrationIcons project={project} />
								</td>
							)}
							{!archivedView && (
								<td className="px-3 py-2 text-right">
									<WeeklyProgress project={project} />
								</td>
							)}
							<td className="px-3 py-2 text-right text-[13px] font-mono font-bold text-muted-foreground whitespace-nowrap">
								{formatRelativeDays(project.lastTrackedAt)}
							</td>
							{archivedView && (
								<td className="px-3 py-2 text-right">
									<RestoreButton
										project={project}
										onRestore={onRestore}
										restoringId={restoringId}
									/>
								</td>
							)}
						</tr>
					))}
				</tbody>
			</table>
		</Panel>
	);
}

function RestoreButton({
	project,
	onRestore,
	restoringId,
}: {
	project: ProjectWithDuration;
	onRestore?: (projectId: string, projectName: string) => void;
	restoringId?: string;
}) {
	// An organisation archives its own projects, and /unarchive answers 409
	// ORGANISATION_PROJECT to a member (#419): the row says whose it is and
	// offers nothing.
	if (!onRestore || project.organisation) return null;
	const isRestoring = restoringId === project.id;
	return (
		<button
			type="button"
			onClick={(e) => {
				// Both — stopPropagation keeps the surrounding tr/card link from
				// firing; preventDefault keeps the browser's default anchor
				// navigation from triggering when the button is inside <Link>.
				e.stopPropagation();
				e.preventDefault();
				onRestore(project.id, project.name);
			}}
			disabled={isRestoring}
			aria-label={`Restore ${project.name}`}
			className={LINKISH}
		>
			{isRestoring ? (
				<Loader2 className="w-3.5 h-3.5 animate-spin" />
			) : (
				<ArchiveRestore className="w-3.5 h-3.5" />
			)}
			Restore
		</button>
	);
}

function SortHeader({
	label,
	sortKey,
	current,
	onSort,
	align = "left",
}: {
	label: string;
	sortKey: SortKey;
	current: SortState;
	onSort: (key: SortKey) => void;
	align?: "left" | "right";
}) {
	const isActive = current.key === sortKey;
	return (
		<th
			scope="col"
			className={cn("px-3 py-2", align === "right" ? "text-right" : "text-left")}
			aria-sort={isActive ? (current.direction === "asc" ? "ascending" : "descending") : "none"}
		>
			<button
				type="button"
				onClick={() => onSort(sortKey)}
				className={cn(
					"inline-flex items-center gap-1 font-bold uppercase tracking-[0.14em] text-[10px] transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring rounded-full",
					isActive ? "text-foreground" : "text-muted-foreground hover:text-foreground",
				)}
			>
				{label}
				{isActive && <span aria-hidden="true">{current.direction === "asc" ? "↑" : "↓"}</span>}
			</button>
		</th>
	);
}

function ProjectsCardList({
	list,
	archivedView,
	onRestore,
	restoringId,
}: {
	list: ProjectWithDuration[];
	archivedView?: boolean;
	onRestore?: (projectId: string, projectName: string) => void;
	restoringId?: string;
}) {
	const timer = useTimerControls();
	return (
		<div className="md:hidden space-y-3">
			{list.map((project) => (
				// FF.8: navigate target and Restore action live as SIBLINGS now,
				// not nested. A <button> inside an <a> is invalid HTML (axe's
				// nested-interactive rule), and screen readers folded Restore
				// into the link instead of exposing it as its own target. The
				// Link covers the descriptive top half; Restore sits in a
				// separated section below.
				<Panel key={project.id} padding="p-0" className="relative overflow-hidden">
					<Link
						to={`/project/${project.id}`}
						className={cn(
							"block pr-5 py-3.5 hover:bg-secondary transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
							!archivedView && timer ? "pl-15" : "pl-5",
						)}
					>
						<div className="flex items-center gap-2 mb-1">
							<span
								className="inline-block w-2 h-2 rounded-full shrink-0"
								style={{ backgroundColor: project.color }}
								aria-hidden="true"
							/>
							<span className="text-sm font-bold text-foreground truncate flex-auto">
								{project.name}
							</span>
							{project.organisation && (
								<OrganisationMark
									name={project.organisation.name}
									logoUrl={project.organisation.logoUrl}
									// Gives way before the project's name does, down to its tile.
									className="min-w-4 shrink-[99999]"
								/>
							)}
							<IntegrationIcons project={project} />
						</div>
						{project.description && (
							<p className="text-xs font-medium text-muted-foreground line-clamp-1 mb-1">
								{project.description}
							</p>
						)}
						<div className="flex items-center justify-between text-xs text-muted-foreground">
							<WeeklyProgress project={project} />
							<span className="font-mono font-bold">
								{formatRelativeDays(project.lastTrackedAt)}
							</span>
						</div>
					</Link>
					{!archivedView && (
						<ProjectTimerButton
							project={project}
							timer={timer}
							className="absolute left-3 top-1/2 -translate-y-1/2 w-9 h-9"
						/>
					)}
					{archivedView && (
						<div className="px-5 py-2.5 border-t border-border">
							<RestoreButton project={project} onRestore={onRestore} restoringId={restoringId} />
						</div>
					)}
				</Panel>
			))}
		</div>
	);
}

function WeeklyProgress({ project }: { project: ProjectWithDuration }) {
	// The contract's figures on a day job it governs, the personal goal's
	// on everything else — the same rule the dashboard's pulse list reads.
	const week = weekGoalView(project);
	const balance =
		week.balance !== null ? <BalanceChip hours={week.balance} className="ml-1.5" /> : null;
	if (week.hours === 0 && !week.goal) {
		// Nothing worked against nothing asked — a week of holidays, or after
		// the contract ended — still carries the balance, as the pulse list's
		// row does.
		return <span className="text-muted-foreground whitespace-nowrap">—{balance}</span>;
	}
	if (!week.goal) {
		return (
			<span className="text-foreground font-mono font-bold whitespace-nowrap">
				{formatDuration(week.hours * 60)}
				{balance}
			</span>
		);
	}
	const pct = Math.min(100, Math.round((week.hours / week.goal) * 100));
	return (
		<span
			className="font-mono font-bold text-foreground whitespace-nowrap"
			title={`${week.hours.toFixed(1)}h of ${week.goal}h (${pct}%)`}
		>
			{week.hours.toFixed(1)}/{week.goal}h{balance}
		</span>
	);
}

function IntegrationIcons({ project }: { project: Project }) {
	const hasGithub = Boolean(project.githubRepo);
	const hasAutostart = project.autostartRepos.length > 0;
	if (!hasGithub && !hasAutostart) {
		return <span className="text-muted-foreground">—</span>;
	}
	return (
		<div className="inline-flex items-center gap-1.5">
			{hasGithub && (
				<GitBranch
					className="w-3.5 h-3.5 text-muted-foreground"
					aria-label={`GitHub repo: ${project.githubRepo}`}
				/>
			)}
			{hasAutostart && (
				<Zap
					className="w-3.5 h-3.5 text-muted-foreground"
					aria-label={`Folders on your computer: ${project.autostartRepos.length}`}
				/>
			)}
		</div>
	);
}
