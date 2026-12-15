/** A note an assistant left, as the app shows it: text, whatever it holds. */
export interface AssistantNote {
	id: string;
	/** The name its token had when it wrote this. */
	assistant: string;
	projectId: string;
	/** The session it is on; undefined when it is on the project itself. */
	sessionId?: string;
	summary: string;
	/** "done", "in_progress", "blocked", or one this release does not know. */
	status?: string;
	nextStep?: string;
	/** A commit, a pull request, a file's path, each one line. */
	references: string[];
	at: string; // ISO datetime
}
