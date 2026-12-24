export interface Project {
	id: string;
	name: string;
	color: string;
	/** The organisation that owns it and reads the hours on it, if any. */
	organisation: string | null;
}

/** A finished session. Instants are milliseconds since the epoch. */
export interface Session {
	id: string;
	projectId: string;
	start: number;
	end: number;
}

export interface Running {
	projectId: string;
	start: number;
}

/**
 * What the popup shows, whichever place the time is kept in. The background
 * writes it to storage after every change and the popup draws what is there, so
 * it opens on the last known state and never waits for the network to draw.
 */
export interface View {
	/** Kept in this browser, or in a connected account. */
	mode: "local" | "account";
	/** The projects offered, and any other that `today` or `running` names. */
	projects: Project[];
	/** Ids of the projects a timer can be started on, in order. */
	offered: string[];
	running: Running | null;
	/** Today's finished sessions, newest first. */
	today: Session[];
	/** Every finished session of this week and the last, newest first. Only of time
	 * kept in this browser: an account is asked for today's alone. */
	sessions?: Session[];
	/** Finished minutes per local day, this week's days at least. */
	days: Record<string, number>;
	/** What "start the last one" starts. */
	last: string | null;
	/** When this was true. */
	asOf: number;
	/** Why it is not newer, or what the person should know. */
	notice: string | null;
}
