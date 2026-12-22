/**
 * Bringing the time tracked in this browser into a connected account.
 *
 * One session at a time, each forgotten here only once the account has it, so
 * a closed tab or a lost network leaves the rest where it was and the next try
 * goes on from there. The session's own id is the request's idempotency key: a
 * try whose answer was lost is not a second session.
 */
import { minutesBetween } from "../lib/time.ts";
import { type Api, ApiError } from "./api.ts";
import type { LocalData } from "./local.ts";
import type { Project, Session } from "./types.ts";

export interface CarryRow {
	/** The project here. */
	id: string;
	name: string;
	color: string;
	sessions: Session[];
	minutes: number;
	/** The account's project the time joins; null makes a new one. */
	joins: Project | null;
}

/** What bringing it in would do, for the person to read first. */
export function carryPlan(data: LocalData, account: Project[]): CarryRow[] {
	// Never an organisation's: hours written there are read by an employer, and
	// a name in common is no consent to that.
	const own = account.filter((p) => p.organisation === null);
	const key = (name: string) => name.trim().toLocaleLowerCase();
	return data.projects.flatMap((p) => {
		const sessions = data.sessions.filter((s) => s.projectId === p.id);
		const joins =
			own.find((a) => a.id === p.carriedTo) ?? own.find((a) => key(a.name) === key(p.name)) ?? null;
		// With no sessions there is only a name to bring, and only a new one.
		if (sessions.length === 0 && (p.archived || p.carriedTo || joins)) return [];
		return {
			id: p.id,
			name: p.name,
			color: p.color,
			sessions,
			minutes: sessions.reduce((sum, s) => sum + minutesBetween(s.start, s.end), 0),
			joins,
		};
	});
}

export interface CarryEvents {
	/** A project here now has its place in the account. */
	onProject(id: string, accountId: string): Promise<void>;
	/** A session is in the account, and must be forgotten here. */
	onSession(id: string): Promise<void>;
	sleep(ms: number): Promise<void>;
}

/** A session the account would not take, and why. It stays in this browser. */
export interface Refused {
	session: Session;
	reason: string;
}

const LONGEST_WAIT_S = 90;

/** Do it again when the API says it was asked too often, at the pace it names. */
async function atItsPace<T>(call: () => Promise<T>, sleep: CarryEvents["sleep"]): Promise<T> {
	for (let tries = 0; ; tries++) {
		try {
			return await call();
		} catch (error) {
			const wait = error instanceof ApiError && error.status === 429 ? error.retryAfter : null;
			if (wait === null || wait > LONGEST_WAIT_S || tries === 5) throw error;
			await sleep(wait * 1000);
		}
	}
}

/** Ends early, throwing, only for what would stop every session after it too. */
export async function carry(
	rows: CarryRow[],
	api: Api,
	{ onProject, onSession, sleep }: CarryEvents,
): Promise<Refused[]> {
	const refused: Refused[] = [];
	for (const row of rows) {
		const target =
			row.joins ?? (await atItsPace(() => api.createProject(row.name, row.color), sleep));
		await onProject(row.id, target.id);
		for (const session of row.sessions) {
			try {
				await atItsPace(() => api.log({ ...session, projectId: target.id }), sleep);
			} catch (error) {
				const itsOwn = error instanceof ApiError && [400, 404, 409, 422].includes(error.status);
				if (!itsOwn) throw error;
				refused.push({ session, reason: error.message });
				continue;
			}
			await onSession(session.id);
		}
	}
	return refused;
}
