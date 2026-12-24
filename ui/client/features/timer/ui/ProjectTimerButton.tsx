import { Play, Square } from "lucide-react";
import { cn } from "@/shared/lib";
import type { TimerControls } from "../model";

interface ProjectTimerButtonProps {
	project: { id: string; name: string };
	/** Null outside the app's shell, where there is no timer to run. */
	timer: TimerControls | null;
	/** No ground of its own while idle, for a row that is itself a wash. */
	bare?: boolean;
	className?: string;
}

/** Runs the timer on a project in one press, whatever it runs on now, and stops it there. */
export function ProjectTimerButton({ project, timer, bare, className }: ProjectTimerButtonProps) {
	if (!timer) return null;
	const running = timer.runningProjectId === project.id;
	const label = running
		? `Stop the timer on ${project.name}`
		: timer.runningProjectId
			? `Switch the timer to ${project.name}`
			: `Start the timer on ${project.name}`;
	const Icon = running ? Square : Play;
	return (
		<button
			type="button"
			onClick={(e) => {
				// A row around it may be a link of its own.
				e.stopPropagation();
				// The second click of a double one would undo the first.
				if (e.detail > 1) return;
				if (running) timer.stop();
				else timer.play(project.id);
			}}
			aria-label={label}
			title={label}
			className={cn(
				"grid place-items-center w-7 h-7 rounded-full shrink-0 transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
				running
					? "bg-accent text-accent-foreground hover:bg-accent/90"
					: cn("text-foreground hover:bg-sidebar-accent", !bare && "bg-secondary"),
				className,
			)}
		>
			<Icon className="w-3 h-3" fill="currentColor" aria-hidden="true" />
		</button>
	);
}
