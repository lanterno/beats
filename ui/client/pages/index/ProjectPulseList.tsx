/**
 * ProjectPulseList Component
 * Compact project rows showing sparkline, today's hours, and goal progress.
 * Designed to show data NOT already in the sidebar (which shows name + weekly hours).
 */

import { Layers, Plus, Star } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import {
	BalanceChip,
	NewProjectDialog,
	sortProjectsForList,
	usePinnedProjects,
	useProjects,
	visibleProjects,
	weekGoalView,
} from "@/entities/project";
import { type DayProjectBreakdown, useWeeklySessionsByProject } from "@/entities/session";
import { ProjectTimerButton, useTimerControls } from "@/features/timer";
import { cn } from "@/shared/lib";
import { Button, EmptyState, GoalRing, Panel } from "@/shared/ui";

/** A section heading on the sky: the mockup's `.lbl`, in ink so it reads there. */
const SKY_HEADING =
	"flex items-center gap-2 px-2 mb-2.5 font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-foreground";

interface ProjectDay {
	isToday: boolean;
	minutes: number;
}

function MiniSparkline({ data, className }: { data: ProjectDay[]; className?: string }) {
	const maxMinutes = Math.max(...data.map((d) => d.minutes), 1);

	return (
		<div className={cn("flex items-end gap-px h-3 shrink-0", className)}>
			{data.map((day, i) => {
				const h = day.minutes > 0 ? Math.max((day.minutes / maxMinutes) * 12, 1.5) : 0;
				return (
					<div
						key={i}
						className={cn(
							"w-1.5 rounded-t-sm origin-bottom",
							day.isToday
								? "bg-accent"
								: day.minutes > 0
									? "bg-muted-foreground/35"
									: "bg-muted-foreground/10",
						)}
						style={{
							height: `${h}px`,
							animation: `sparkGrow 300ms ease-out ${i * 40}ms both`,
						}}
					/>
				);
			})}
		</div>
	);
}

/** Each project's days, of the projects that have hours in the week. */
function byProject(week: DayProjectBreakdown[]): Map<string, ProjectDay[]> {
	const worked = new Set(week.flatMap((day) => day.segments.map((s) => s.projectId)));
	return new Map(
		[...worked].map((id) => [
			id,
			week.map((day) => ({
				isToday: day.isToday,
				minutes: day.segments.find((s) => s.projectId === id)?.minutes ?? 0,
			})),
		]),
	);
}

export function ProjectPulseList() {
	const navigate = useNavigate();
	const timer = useTimerControls();
	const { data: projects } = useProjects({ timerRuns: Boolean(timer?.runningProjectId) });
	// The running session counts here as it does in the sidebar and in This Week beside it.
	const { data: week } = useWeeklySessionsByProject(projects);
	const [dialogOpen, setDialogOpen] = useState(false);

	const days = useMemo(() => (week ? byProject(week) : undefined), [week]);

	const { pins, toggle: togglePinId, isPinned } = usePinnedProjects();
	const counted = visibleProjects(projects).map((project) => {
		if (!days) return project;
		const minutes = (days.get(project.id) ?? []).reduce((sum, day) => sum + day.minutes, 0);
		return { ...project, weeklyMinutes: Math.round(minutes) };
	});
	const sorted = sortProjectsForList(counted, { pinnedIds: pins });

	if (sorted.length === 0) {
		return (
			<div>
				<h2 className={SKY_HEADING}>
					<Layers className="w-3.5 h-3.5 text-muted-foreground" />
					Projects
				</h2>
				<Panel padding="p-0" className="flex flex-col items-center">
					<EmptyState variant="seedling" message="No projects yet. Create one to start tracking." />
					<Button type="button" size="sm" className="mb-5" onClick={() => setDialogOpen(true)}>
						<Plus className="w-3.5 h-3.5" />
						New project
					</Button>
				</Panel>
				<NewProjectDialog
					open={dialogOpen}
					onClose={() => setDialogOpen(false)}
					onCreated={(project) => navigate(`/project/${project.id}`)}
				/>
			</div>
		);
	}

	return (
		<div>
			<h2 className={SKY_HEADING}>
				<Layers className="w-3.5 h-3.5 text-muted-foreground" />
				Projects
			</h2>

			<Panel padding="px-4 py-2.5" className="@container">
				<div className="flex flex-col">
					{sorted.map((project) => {
						const summary = days?.get(project.id);
						const todayHours = (summary?.find((day) => day.isToday)?.minutes ?? 0) / 60;
						// A contract may count the hours on other projects of the organisation:
						// a week it was worked in is not a quiet one.
						const isInactive = project.weeklyMinutes === 0 && !project.contractWorked;
						// The contract's expected and worked on a day job it governs, with
						// the running balance; the personal goal's figures on everything else.
						const goal = weekGoalView(project);
						const goalPct = goal.goal ? Math.min((goal.hours / goal.goal) * 100, 100) : null;

						const pinned = isPinned(project.id);
						// The bars give way to the name in a narrow list, and sooner beside the
						// balance chip and the day's hours.
						const crowded = goal.balance !== null && todayHours > 0;
						return (
							<div key={project.id} className="border-t border-border first:border-t-0">
								<div
									className={cn(
										"group relative flex items-center gap-2.5 pl-3 pr-5 py-2 -mx-2.5 my-0.5 rounded-xl hover:bg-secondary transition-colors",
									)}
								>
									<button
										type="button"
										onClick={() => navigate(`/project/${project.id}`)}
										className="flex items-center gap-2.5 flex-1 min-w-0 text-left rounded-lg focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
									>
										{/* A quiet week dims the marks and greys the name, never the row: the
										    balance chip of a day job owing hours must not fade with it. */}
										<div
											className={cn("w-2 h-2 rounded-full shrink-0", isInactive && "opacity-45")}
											style={{ backgroundColor: project.color }}
										/>
										<span
											className={cn(
												"text-[13.5px] font-bold truncate min-w-0 flex-1",
												isInactive ? "text-muted-foreground" : "text-foreground",
											)}
											title={project.name}
										>
											{project.name}
										</span>

										{summary && (
											<MiniSparkline
												data={summary}
												className={cn(
													crowded ? "hidden @md:flex" : "hidden sm:@xs:flex",
													isInactive && "opacity-45",
												)}
											/>
										)}

										{todayHours > 0 && (
											<span className="text-xs font-mono font-bold shrink-0 text-right text-foreground">
												{todayHours.toFixed(1)}h
											</span>
										)}

										{goalPct !== null && (
											<GoalRing
												percent={goalPct}
												size={22}
												strokeWidth={2.5}
												isCap={goal.goalType === "cap"}
											/>
										)}
										{goal.balance !== null && <BalanceChip hours={goal.balance} />}
									</button>
									<ProjectTimerButton project={project} timer={timer} />
									{/* In the row's right padding, so a hidden pin takes no room from the name. */}
									<button
										type="button"
										onClick={() => togglePinId(project.id)}
										aria-label={pinned ? `Unpin ${project.name}` : `Pin ${project.name}`}
										aria-pressed={pinned}
										title={pinned ? "Unpin from top" : "Pin to top"}
										className={cn(
											"absolute right-0.5 top-1/2 -translate-y-1/2 p-0.5 rounded-full transition-all focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
											pinned
												? "text-accent-ink"
												: "text-muted-foreground/50 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 hover:text-accent-ink",
										)}
									>
										<Star
											className="w-3 h-3"
											fill={pinned ? "currentColor" : "none"}
											aria-hidden="true"
										/>
									</button>
								</div>
							</div>
						);
					})}
				</div>
			</Panel>
		</div>
	);
}
