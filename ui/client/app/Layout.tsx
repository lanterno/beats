/**
 * Layout Component
 * Sidebar-based shell with persistent timer for all authenticated pages.
 * Desktop: fixed left sidebar (w-72) + offset main content.
 * Mobile: sticky header with hamburger drawer.
 * Handles favicon indicator, keyboard shortcuts, command palette, and focus mode.
 */
import { useCallback, useLayoutEffect, useMemo, useState } from "react";
import { Outlet, useLocation, useNavigationType } from "react-router";
import { useNudgeNotifications } from "@/entities/coach";
import { useProjects, visibleProjects } from "@/entities/project";
import { type TimerControls, useTimer } from "@/features/timer";
import {
	parseUtcIso,
	useCommandActions,
	useFavicon,
	useKeyboardShortcuts,
	useSyncEngine,
	useTheme,
	useTimerNotification,
} from "@/shared/lib";
import { CommandPalette, FocusMode, SkyBackdrop } from "@/shared/ui";
import { StatusBanner } from "@/shared/ui/status-banner";
import { NewAccessNotice } from "@/widgets/new-access";
import { MobileHeader, Sidebar } from "@/widgets/sidebar";

/** Where the person is answering an assistant or the browser extension, which news of anything else would interrupt. */
const ANSWERING = /^\/(connect-assistant|connect-browser|assistant-requests)(\/|$)/;

export function Layout() {
	const { data: projects } = useProjects();
	const timer = useTimer();
	const location = useLocation();
	const navigationType = useNavigationType();
	const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
	const [focusModeOpen, setFocusModeOpen] = useState(false);

	// A page opens at its top. Going back (POP) is left to the browser, which remembers the
	// place, and a hash names a section that is scrolled to by itself, but for one like
	// `#repo=beats`, which is a filter of Insights (`useUrlParam`).
	// biome-ignore lint/correctness/useExhaustiveDependencies: on a change of page alone, not of ?week= or ?tab=
	useLayoutEffect(() => {
		const section = location.hash !== "" && !location.hash.includes("=");
		if (navigationType !== "POP" && !section) window.scrollTo(0, 0);
	}, [location.pathname]);

	// Initialize theme + density from localStorage
	useTheme();

	// Start the offline mutation sync engine exactly once.
	useSyncEngine();

	const projectsList = projects || [];
	const activeProjects = visibleProjects(projectsList);
	// Picked for the next start: the last one used, unless it has gone since (archived, or
	// another account's in this browser), or the only one there is.
	const picked = activeProjects.some((p) => p.id === timer.selectedProjectId)
		? timer.selectedProjectId
		: activeProjects.length === 1
			? activeProjects[0].id
			: null;
	const selectedProjectId = timer.isRunning ? timer.selectedProjectId : picked;
	const selectedProject = projectsList.find((p) => p.id === selectedProjectId);
	const controls = useMemo<TimerControls>(
		() => ({
			runningProjectId: timer.isRunning ? timer.selectedProjectId : null,
			play: timer.playTimer,
			stop: timer.stopTimer,
		}),
		[timer.isRunning, timer.selectedProjectId, timer.playTimer, timer.stopTimer],
	);

	// Compute total seconds (handles custom start time)
	let totalSeconds = timer.elapsedSeconds;
	if (timer.customStartTime && timer.isRunning) {
		const startDate = parseUtcIso(timer.customStartTime);
		const now = new Date();
		totalSeconds = Math.floor((now.getTime() - startDate.getTime()) / 1000);
	}

	useFavicon(timer.isRunning, selectedProject?.color);
	useTimerNotification(timer.isRunning, timer.elapsedSeconds, selectedProject?.name);
	// Pete's nudges, once a switch in Settings is on and the browser allows it.
	useNudgeNotifications();

	const toggleTimer = useCallback(() => {
		if (timer.isRunning) {
			timer.stopTimer();
		} else if (selectedProjectId) {
			timer.startTimer(selectedProjectId);
		}
	}, [timer, selectedProjectId]);

	const selectProjectByIndex = useCallback(
		(index: number) => {
			if (index < activeProjects.length) {
				timer.selectProject(activeProjects[index].id);
			}
		},
		[activeProjects, timer],
	);

	const toggleFocusMode = useCallback(() => {
		// Only open focus mode if timer is running
		setFocusModeOpen((prev) => {
			if (!prev && !timer.isRunning) return false;
			return !prev;
		});
	}, [timer.isRunning]);

	const shortcutActions = useMemo(
		() => ({
			selectProject: selectProjectByIndex,
			openCommandPalette: () => setCommandPaletteOpen(true),
			toggleFocusMode,
		}),
		[selectProjectByIndex, toggleFocusMode],
	);

	useKeyboardShortcuts(shortcutActions);

	const {
		items: commandItems,
		recencyBoost,
		recordInvocation,
	} = useCommandActions({
		projects: activeProjects.map((p) => ({ id: p.id, name: p.name, color: p.color })),
		isTimerRunning: timer.isRunning,
		onToggleTimer: toggleTimer,
	});

	const timerProps = {
		projects: projectsList,
		isRunning: timer.isRunning,
		selectedProjectId,
		elapsedSeconds: timer.elapsedSeconds,
		customStartTime: timer.customStartTime,
		startTimer: timer.startTimer,
		stopTimer: timer.stopTimer,
		pausedAt: timer.pausedAt,
		pauseTimer: timer.pauseTimer,
		selectProject: timer.selectProject,
		setCustomStartTime: timer.setCustomStartTime,
		controls,
	};

	return (
		// No background here: the sky sits at z-index -1 and a painted ancestor
		// would cover it (see the `.sky` note in global.css).
		<div className="min-h-screen">
			<SkyBackdrop />

			{/* Desktop sidebar */}
			<Sidebar {...timerProps} onOpenCommandPalette={() => setCommandPaletteOpen(true)} />

			{/* Mobile header + drawer */}
			<MobileHeader {...timerProps} />

			{/* What customers are told is happening, when it is not "operational" */}
			<StatusBanner />

			{/* An assistant, passkey or linked sign-in this browser has not told them of */}
			{!ANSWERING.test(location.pathname) && <NewAccessNotice />}

			{/* Main content area */}
			{/* on-sky: the headings and captions the pages set straight on the sky */}
			<main
				className="lg:ml-72 on-sky peer-data-open/notice:pb-[26rem] lg:peer-data-open/notice:pb-88"
				key={location.pathname}
			>
				<div style={{ animation: "fadeSlideIn 200ms ease-out both" }}>
					<Outlet context={controls} />
				</div>
			</main>

			{/* Command palette */}
			<CommandPalette
				open={commandPaletteOpen}
				onClose={() => setCommandPaletteOpen(false)}
				items={commandItems}
				onInvoke={(id) => {
					recordInvocation(id);
					setCommandPaletteOpen(false);
				}}
				recencyBoost={recencyBoost}
			/>

			{/* Focus mode */}
			<FocusMode
				open={focusModeOpen}
				onClose={() => setFocusModeOpen(false)}
				isRunning={timer.isRunning}
				totalSeconds={totalSeconds}
				projectName={selectedProject?.name}
				projectColor={selectedProject?.color}
				onStop={() => {
					timer.stopTimer();
					setFocusModeOpen(false);
				}}
			/>
		</div>
	);
}
