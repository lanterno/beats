export interface TimerState {
	isRunning: boolean;
	selectedProjectId: string | null;
	elapsedSeconds: number;
	customStartTime: string | null;
}

/** What the API says a switch did; `running` is null when only the stop could be made. */
export interface TimerSwitch {
	running: { project_id: string; start: string } | null;
	changed: boolean;
}

/**
 * The one timer, as the pages reach it. `useTimer` lives once, in `Layout`; a page calling
 * it again would have a second clock.
 */
export interface TimerControls {
	/** The project the timer runs on; null while it is stopped. */
	runningProjectId: string | null;
	/**
	 * Starts the timer on a project, or switches it there. Whether the server has it: false
	 * when it said no, which a toast says, and while the write waits for a connection.
	 */
	play: (projectId: string) => Promise<boolean>;
	stop: () => Promise<void>;
}

export interface TimerStatus {
	isBeating: boolean;
	project: string | null;
	since: string | null;
	soFar: string | null;
}
