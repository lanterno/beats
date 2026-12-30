/**
 * Index Page
 * Dashboard with productivity score, compact week bar, session feed, and project pulse.
 */
import { CloudOff } from "lucide-react";
import { useRef } from "react";
import { LoadingSpinner, useProjects, visibleProjects } from "@/entities/project";
import { useAllBeats } from "@/entities/session";
import { QuickLog } from "@/features/quick-log";
import { useTimerControls } from "@/features/timer";
import { describeError, waitingFor } from "@/shared/api";
import { takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { DailyBrief } from "./DailyBrief";
import { FirstRun } from "./FirstRun";
import { FlowHeadline } from "./FlowHeadline";
import { HeardOf } from "./HeardOf";
import { Inbox } from "./Inbox";
import { hasEnoughForFigures, hasJustBegun } from "./newcomer";
import { ProductivityScore } from "./ProductivityScore";
import { ProjectPulseList } from "./ProjectPulseList";
import { TodayFeed } from "./TodayFeed";
import { WeekPanel } from "./WeekPanel";

export default function Index() {
	const projects = useProjects();
	const beats = useAllBeats();
	const timer = useTimerControls();
	// Whether this visit began on the first screen, whose button had the focus.
	const firstRef = useRef(false);

	// Nothing here draws without the projects, so until they come the page says
	// why: still loading, a server it cannot reach (the read keeps trying, so the
	// page fills in by itself once it answers), or a refusal it gave up on.
	const waiting = waitingFor(projects);
	if (waiting === "loading" || (!waiting && waitingFor(beats) === "loading")) {
		return <LoadingSpinner message="Loading your projects..." />;
	}
	if (waiting === "unreachable") {
		return (
			<div className="min-h-screen flex items-center justify-center px-6">
				<div className="text-center max-w-sm" role="status">
					<CloudOff className="w-8 h-8 text-muted-foreground mx-auto mb-4" aria-hidden="true" />
					<p className="text-foreground text-base font-bold">Can't reach the server right now.</p>
					<p className="text-muted-foreground text-sm mt-1">
						The app keeps trying, and this page fills in as soon as the server answers.
					</p>
				</div>
			</div>
		);
	}
	if (waiting === "failed") {
		return (
			<div className="min-h-screen flex items-center justify-center px-6">
				<div className="text-center max-w-sm" role="alert">
					<p className="text-foreground text-base font-bold">Your projects could not be loaded.</p>
					<p className="text-muted-foreground text-sm mt-1">
						{describeError(projects.error, "The server refused the request.")}
					</p>
					<Button variant="outline" size="sm" className="mt-4" onClick={() => projects.refetch()}>
						Try again
					</Button>
				</div>
			</div>
		);
	}

	if (beats.data?.length === 0) {
		firstRef.current = true;
		return (
			<>
				{/* What waits for an answer waits here too: an assistant's request lapses in a day. */}
				<div className="max-w-xl mx-auto px-4 sm:px-6 pt-6 empty:hidden">
					<Inbox />
				</div>
				<FirstRun projects={visibleProjects(projects.data)} timer={timer} />
			</>
		);
	}

	// Sessions that could not be read say nothing about the account: the page is whole.
	const figures = !beats.data || hasEnoughForFigures(beats.data);

	return (
		<div className="max-w-6xl mx-auto px-6 py-6">
			{firstRef.current ? (
				<h1 ref={takeFocus} tabIndex={-1} className="sr-only">
					{timer?.runningProjectId ? "The clock is running" : "Today"}
				</h1>
			) : (
				<h1 className="sr-only">Today</h1>
			)}
			{figures ? (
				<>
					<div>
						<ProductivityScore />
					</div>

					<div className="grid grid-cols-1 lg:grid-cols-2 gap-5 mt-5">
						<DailyBrief />
						<Inbox />
					</div>
				</>
			) : (
				<Inbox />
			)}

			{beats.data && hasJustBegun(beats.data, new Date()) && <HeardOf />}

			<div className="mt-5">
				<FlowHeadline />
			</div>

			{figures && (
				<div className="mt-5">
					<WeekPanel />
				</div>
			)}

			<div className="grid grid-cols-1 lg:grid-cols-5 gap-6 mt-5">
				<div className="lg:col-span-3 space-y-4">
					<TodayFeed />
					<QuickLog />
				</div>
				<div className="lg:col-span-2">
					<ProjectPulseList />
				</div>
			</div>
		</div>
	);
}
