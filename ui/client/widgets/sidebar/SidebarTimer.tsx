/**
 * Sidebar Timer Component
 * Vertical timer card with prominent display and full-width controls.
 * A wash block, as in the mockup's `.timer`: the elapsed figure in the
 * display face, the primary action an accent pill, idle in the wash.
 */

import { Calendar, Pause, Play, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { ProjectPicker, type ProjectWithDuration } from "@/entities/project";
import type { TimerControls } from "@/features/timer";
import {
	cn,
	describeWhen,
	formatDuration,
	formatSecondsToTime,
	formatTime,
	parseUtcIso,
	toIsoDate,
} from "@/shared/lib";
import { AnimatedDigits, LocalTimeInput } from "@/shared/ui";
import { stopToOffer } from "./stopToOffer";

export interface TimerProps {
	projects: ProjectWithDuration[];
	isRunning: boolean;
	selectedProjectId: string | null;
	elapsedSeconds: number;
	customStartTime: string | null;
	startTimer: (projectId: string, startTime?: string) => void;
	stopTimer: (customStopTime?: string) => Promise<boolean>;
	/** When it was paused, if it is to go on. */
	pausedAt: string | null;
	pauseTimer: () => void;
	selectProject: (projectId: string | null) => void;
	setCustomStartTime: (startTime: string | null) => void;
	/** The same timer, as a project's play button takes it. */
	controls: TimerControls;
}

const PILL =
	"w-full inline-flex items-center justify-center gap-1.5 rounded-full px-4 py-2.5 text-sm font-bold transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";

const QUIET =
	"bg-sidebar-accent text-foreground hover:bg-[color-mix(in_srgb,var(--color-sidebar-accent),var(--color-foreground)_8%)]";

const TOGGLE =
	"inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors";

// The mockup's `.dlg input`: a wash, no border, the figures face.
const FIELD =
	"w-full rounded-md bg-secondary px-3 py-2 text-[13.5px] font-mono font-bold text-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent";

export function SidebarTimer({
	projects,
	isRunning,
	selectedProjectId,
	elapsedSeconds,
	customStartTime,
	startTimer,
	stopTimer,
	pausedAt,
	pauseTimer,
	selectProject,
	setCustomStartTime,
}: TimerProps) {
	const [showStartTimeInput, setShowStartTimeInput] = useState(false);
	const [showStopTimeInput, setShowStopTimeInput] = useState(false);
	const [customStopTime, setCustomStopTime] = useState<string | null>(null);

	// A time typed for one session is not the next one's, and a project's play button
	// changes the session past this panel.
	// biome-ignore lint/correctness/useExhaustiveDependencies: the session is the trigger
	useEffect(() => {
		if (isRunning) setShowStartTimeInput(false);
		setShowStopTimeInput(false);
		setCustomStopTime(null);
	}, [isRunning, selectedProjectId]);

	const selectedProject = projects.find((p) => p.id === selectedProjectId);

	let totalSeconds = elapsedSeconds;
	if (customStartTime && isRunning) {
		const startDate = parseUtcIso(customStartTime);
		const now = new Date();
		totalSeconds = Math.floor((now.getTime() - startDate.getTime()) / 1000);
	}

	// The clock's figure alone does not say that a timer was left on overnight.
	const sinceAnEarlierDay =
		isRunning &&
		customStartTime &&
		toIsoDate(parseUtcIso(customStartTime)) !== toIsoDate(new Date())
			? customStartTime
			: null;

	// A pause is a break in a day. By the next one the timer was simply stopped.
	const paused =
		!isRunning &&
		selectedProject &&
		pausedAt &&
		toIsoDate(new Date(pausedAt)) === toIsoDate(new Date())
			? pausedAt
			: null;

	const handleStart = () => {
		if (selectedProjectId) {
			if (showStartTimeInput) {
				if (!customStartTime) {
					toast.error("Fill in the whole start time first.");
					return;
				}
				if (new Date(customStartTime) > new Date()) {
					toast.error("The start is still to come. Choose a time that has passed.");
					return;
				}
				startTimer(selectedProjectId, customStartTime);
			} else {
				startTimer(selectedProjectId);
			}
			setShowStartTimeInput(false);
		}
	};

	const handleStop = async () => {
		const project = selectedProject;
		if (showStopTimeInput && !customStopTime) {
			toast.error("Fill in the whole stop time first.");
			return;
		}
		const stopTime = showStopTimeInput && customStopTime ? customStopTime : undefined;
		const endDate = stopTime ? new Date(stopTime) : new Date();
		if (endDate > new Date()) {
			toast.error("That time is still to come. Choose a time that has passed.");
			return;
		}
		let minutes = Math.floor(elapsedSeconds / 60);
		if (customStartTime) {
			const startDate = parseUtcIso(customStartTime);
			if (stopTime && endDate < startDate) {
				toast.error(
					`The timer started ${describeWhen(customStartTime)}. Choose a time to stop after that.`,
				);
				return;
			}
			minutes = Math.floor((endDate.getTime() - startDate.getTime()) / 1000 / 60);
		}
		const stopping = stopTimer(stopTime);
		setShowStartTimeInput(false);
		setShowStopTimeInput(false);
		setCustomStartTime(null);
		setCustomStopTime(null);
		if ((await stopping) && project) {
			toast(
				<div className="flex items-center gap-2.5">
					<div
						className="w-2.5 h-2.5 rounded-full shrink-0"
						style={{ backgroundColor: project.color }}
					/>
					<div className="min-w-0">
						<p className="text-sm font-medium text-foreground">
							{formatDuration(minutes)}{" "}
							<span className="text-muted-foreground font-normal">logged to</span> {project.name}
						</p>
					</div>
				</div>,
			);
		}
	};

	return (
		<div className="rounded-[1.375rem] bg-secondary px-3 pt-4 pb-3.5 transition-colors duration-300">
			{/* Timer display */}
			<div className="text-center mb-3">
				<AnimatedDigits
					value={formatSecondsToTime(totalSeconds)}
					className={cn(
						"font-heading text-3xl font-extrabold tracking-[-0.01em] leading-none",
						isRunning ? "text-foreground" : "text-muted-foreground",
					)}
				/>
				{isRunning && selectedProject && (
					<div className="flex items-center justify-center gap-1.5 mt-1.5">
						<span className="w-1.5 h-1.5 rounded-full bg-accent animate-pulse" />
						<div
							className="w-2 h-2 rounded-full shrink-0"
							style={{ backgroundColor: selectedProject.color }}
						/>
						<span className="text-muted-foreground text-[12.5px] font-medium truncate max-w-[140px]">
							{selectedProject.name}
						</span>
					</div>
				)}
				{sinceAnEarlierDay && (
					<p className="mt-1.5 text-muted-foreground text-[12.5px] font-medium">
						Since {describeWhen(sinceAnEarlierDay)}
					</p>
				)}
				{paused && (
					<p className="mt-1.5 text-muted-foreground text-[12.5px] font-medium">
						Paused at {formatTime(paused)}
					</p>
				)}
			</div>

			{/* Project picker (when not running). Archived projects are filtered
			    via the shared selector inside ProjectPicker; the running timer
			    keeps showing its project even if it gets archived mid-session
			    (selectedProject lookup above is unfiltered). */}
			{!isRunning && (
				<div className="mb-3">
					<ProjectPicker
						projects={projects}
						value={selectedProjectId}
						onChange={selectProject}
						compact
						ariaLabel="Timer project"
					/>
				</div>
			)}

			{/* Action button */}
			{isRunning ? (
				<div className="space-y-2">
					<div className="flex gap-2">
						<button
							type="button"
							onClick={handleStop}
							className={cn(PILL, "bg-accent text-accent-foreground hover:bg-accent/90")}
						>
							<Square className="w-3 h-3" fill="currentColor" />
							Stop
						</button>
						<button type="button" onClick={pauseTimer} className={cn(PILL, QUIET)}>
							<Pause className="w-3 h-3" fill="currentColor" />
							Pause
						</button>
					</div>

					<div className="flex items-center justify-center">
						<button
							type="button"
							onClick={() => {
								setShowStopTimeInput(!showStopTimeInput);
								if (!showStopTimeInput && !customStopTime) {
									setCustomStopTime(stopToOffer(customStartTime, new Date()).toISOString());
								}
							}}
							className={cn(TOGGLE, showStopTimeInput && "bg-sidebar-accent text-foreground")}
						>
							<Calendar className="w-3 h-3" />
							Custom stop
						</button>
					</div>

					{showStopTimeInput && (
						<LocalTimeInput
							aria-label="Stop time"
							initial={customStopTime}
							onChange={setCustomStopTime}
							className={FIELD}
						/>
					)}
				</div>
			) : (
				<div className="space-y-2">
					<button
						type="button"
						onClick={handleStart}
						disabled={!selectedProjectId}
						className={cn(
							PILL,
							// The mockup's `.timer.idle .btn`: the wash, so the accent
							// pill is the running state alone.
							!selectedProjectId
								? "bg-sidebar-accent text-muted-foreground cursor-not-allowed"
								: QUIET,
						)}
					>
						<Play className="w-3 h-3" fill="currentColor" />
						{paused ? "Go on" : "Start"}
					</button>

					{selectedProjectId && (
						<div className="flex items-center justify-center">
							<button
								type="button"
								onClick={() => {
									setShowStartTimeInput(!showStartTimeInput);
									if (!showStartTimeInput && !customStartTime) {
										setCustomStartTime(new Date(Date.now() - 60 * 60 * 1000).toISOString());
									}
								}}
								className={cn(TOGGLE, showStartTimeInput && "bg-sidebar-accent text-foreground")}
							>
								<Calendar className="w-3 h-3" />
								Custom start
							</button>
						</div>
					)}

					{showStartTimeInput && (
						<LocalTimeInput
							aria-label="Start time"
							initial={customStartTime}
							onChange={setCustomStartTime}
							className={FIELD}
						/>
					)}
				</div>
			)}
		</div>
	);
}
