export interface TimerState {
	isRunning: boolean;
	selectedProjectId: string | null;
	elapsedSeconds: number;
	customStartTime: string | null;
	/**
	 * When the timer was paused, until it runs again or another project is picked. A pause is
	 * a stop: the server knows nothing of it, and the gap it leaves is the break. Absent from
	 * a state an older release stored.
	 */
	pausedAt?: string | null;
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
	/**
	 * Whether the stop stands: false when the server said no, or it waits for the person to
	 * sign in again, which a toast says.
	 */
	stop: () => Promise<boolean>;
}

export interface TimerStatus {
	isBeating: boolean;
	project: string | null;
	since: string | null;
	soFar: string | null;
}
