/**
 * The few calls a connected browser makes, all of them routes a paired device
 * may reach (`DEVICE_ALLOWED_PREFIXES` in `api/src/server.py`).
 */
import { API_URL } from "../config.ts";
import { dayOf, parseInstant } from "../lib/time.ts";
import { assignColor } from "./colors.ts";
import type { Project, Running, Session } from "./types.ts";

/** The API answered, and the answer was no. `message` is its own sentence. */
export class ApiError extends Error {
	readonly status: number;
	readonly code: string;
	/** Seconds to wait, when it was asked too often. */
	readonly retryAfter: number | null;

	constructor(status: number, code: string, message: string, retryAfter: number | null = null) {
		super(message);
		this.status = status;
		this.code = code;
		this.retryAfter = retryAfter;
	}

	/** The token is no longer any use: revoked, or its account is gone. */
	get disconnected(): boolean {
		return this.status === 401 || this.code === "DEVICE_REVOKED";
	}
}

/** No answer from the API: the network, or a gateway answering in its place. */
export class Unreachable extends Error {}

interface ProjectJson {
	id: string;
	name: string;
	color: string | null;
	organisation: { name: string } | null;
}

interface SessionJson {
	id: string;
	project_id: string;
	start: string;
	end: string | null;
}

interface TimerJson {
	isBeating: boolean;
	project?: ProjectJson | null;
	since?: string | null;
	last_beat?: { project_id: string } | null;
}

export interface Timer {
	running: Running | null;
	/** The project it runs on, which may be on no list: an archived one. */
	project: Project | null;
	lastProjectId: string | null;
}

const toProject = (p: ProjectJson): Project => ({
	id: p.id,
	name: p.name,
	color: p.color ?? assignColor(p.id),
	organisation: p.organisation?.name ?? null,
});

const iso = (at: number) => new Date(at).toISOString();

// The API can start from nothing, which takes it several seconds.
const TIMEOUT_MS = 25_000;

export type Api = ReturnType<typeof createApi>;

export function createApi(token: string | null, fetcher: typeof fetch = (...a) => fetch(...a)) {
	async function call<T>(
		method: string,
		path: string,
		body?: unknown,
		headers: Record<string, string> = {},
	): Promise<T> {
		let response: Response;
		try {
			response = await fetcher(`${API_URL}${path}`, {
				method,
				headers: {
					...(body === undefined ? {} : { "Content-Type": "application/json" }),
					...(token ? { Authorization: `Bearer ${token}` } : {}),
					...headers,
				},
				body: body === undefined ? undefined : JSON.stringify(body),
				// The token is the whole of the authorisation; no cookie goes along.
				credentials: "omit",
				signal: AbortSignal.timeout(TIMEOUT_MS),
			});
		} catch (error) {
			throw new Unreachable("The server can't be reached.", { cause: error });
		}
		if (response.ok) return (await response.json()) as T;

		const envelope = (await response.json().catch(() => null)) as {
			detail?: string;
			code?: string;
		} | null;
		if (!envelope?.code && [502, 503, 504].includes(response.status)) {
			throw new Unreachable("The server can't be reached.");
		}
		const wait = Number(response.headers.get("Retry-After"));
		throw new ApiError(
			response.status,
			envelope?.code ?? `HTTP_${response.status}`,
			envelope?.detail ?? `The server answered ${response.status}.`,
			wait > 0 ? wait : null,
		);
	}

	/** Every session that started on the local day `now` is on, a running one too. */
	const sessionsOf = (now: number, timeZone: string) =>
		call<SessionJson[]>(
			"GET",
			`/api/beats/?date_filter=${dayOf(now)}&tz=${encodeURIComponent(timeZone)}`,
		);

	return {
		/** Spend a pairing code for this browser's own token. */
		async pair(code: string, deviceName: string): Promise<{ token: string; deviceId: string }> {
			const made = await call<{ device_token: string; device_id: string }>(
				"POST",
				"/api/device/pair/exchange",
				{ code, device_name: deviceName, app: "browser_extension" },
			);
			return { token: made.device_token, deviceId: made.device_id };
		},

		async projects({ archived = false } = {}): Promise<Project[]> {
			const list = await call<ProjectJson[]>("GET", `/api/projects/?archived=${archived}`);
			return list.map(toProject);
		},

		async createProject(name: string, color?: string): Promise<Project> {
			return toProject(await call<ProjectJson>("POST", "/api/projects/", { name, color }));
		},

		async timer(): Promise<Timer> {
			const status = await call<TimerJson>("GET", "/api/timer/status");
			if (status.isBeating && status.project && status.since) {
				const project = toProject(status.project);
				const running = { projectId: project.id, start: parseInstant(status.since) };
				return { running, project, lastProjectId: project.id };
			}
			return { running: null, project: null, lastProjectId: status.last_beat?.project_id ?? null };
		},

		async start(projectId: string, at: number): Promise<Running> {
			const beat = await call<SessionJson>(
				"POST",
				`/api/projects/${encodeURIComponent(projectId)}/start`,
				{ time: iso(at) },
			);
			return { projectId: beat.project_id, start: parseInstant(beat.start) };
		},

		/**
		 * Stop `running` and nothing else: the API refuses with TIMER_CHANGED when
		 * another device has started something since this browser last looked.
		 */
		async stop(running: Running, at: number): Promise<void> {
			await call("POST", "/api/projects/stop", {
				time: iso(at),
				expected: { project_id: running.projectId, start: iso(running.start), end: null },
			});
		},

		/**
		 * Move the start of `running` back to `start`. The timer's own answer does not name
		 * the session, so it is looked up among today's: null when it is not there, having
		 * begun on another day or been stopped elsewhere.
		 */
		async startEarlier(
			running: Running,
			start: number,
			now: number,
			timeZone: string,
		): Promise<Running | null> {
			const open = (await sessionsOf(now, timeZone)).find(
				(s) =>
					!s.end && s.project_id === running.projectId && parseInstant(s.start) === running.start,
			);
			if (!open) return null;
			const beat = await call<SessionJson>("PUT", "/api/beats/", {
				id: open.id,
				project_id: open.project_id,
				start: iso(start),
				expected: { project_id: open.project_id, start: open.start, end: null },
			});
			return { projectId: beat.project_id, start: parseInstant(beat.start) };
		},

		/** The finished sessions that started on the local day `now` is on. */
		async today(now: number, timeZone: string): Promise<Session[]> {
			return (await sessionsOf(now, timeZone))
				.flatMap((s) =>
					s.end
						? {
								id: s.id,
								projectId: s.project_id,
								start: parseInstant(s.start),
								end: parseInstant(s.end),
							}
						: [],
				)
				.sort((a, b) => b.start - a.start);
		},

		/** Finished minutes per local day of `week`, seven days from a Monday. */
		async days(week: string[], timeZone: string): Promise<Record<string, number>> {
			const found = await call<{ date: string; total_minutes: number }[]>(
				"GET",
				`/api/analytics/heatmap?week_of=${week[0]}&tz=${encodeURIComponent(timeZone)}`,
			);
			return Object.fromEntries(found.map((d) => [d.date, d.total_minutes]));
		},

		/** Log a finished session. The same `id` twice is one session. */
		async log(session: Session): Promise<void> {
			await call(
				"POST",
				"/api/beats/",
				{ project_id: session.projectId, start: iso(session.start), end: iso(session.end) },
				{ "X-Client-Id": session.id },
			);
		},

		async deleteSession(id: string): Promise<void> {
			await call("DELETE", `/api/beats/${encodeURIComponent(id)}`);
		},
	};
}
