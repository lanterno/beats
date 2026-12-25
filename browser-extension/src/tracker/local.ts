/**
 * The timer with no account: everything it knows, and every change to it, as
 * plain functions from one state to the next. `background.ts` keeps the state
 * in the browser's storage and is the only writer.
 */
import { dayOf, minutesBetween, weekOf } from "../lib/time.ts";
import { nextColor } from "./colors.ts";
import type { Running, Session, View } from "./types.ts";

export interface LocalProject {
	id: string;
	name: string;
	color: string;
	/** Taken off the list. Its sessions still count, so it stays. */
	archived: boolean;
	/** The account's project it was carried to, once it has been. */
	carriedTo?: string;
}

export interface LocalData {
	projects: LocalProject[];
	/** In the order they ended. */
	sessions: Session[];
	running: Running | null;
}

export const EMPTY: LocalData = { projects: [], sessions: [], running: null };

export const NAME_LENGTH = 80;

/** Something the person asked for that cannot be done, in words for them. */
export class Refusal extends Error {}

const sameName = (a: string, b: string) =>
	a.trim().toLocaleLowerCase() === b.trim().toLocaleLowerCase();

function checkedName(data: LocalData, name: string, except?: string): string {
	const clean = name.trim().replace(/\s+/g, " ").slice(0, NAME_LENGTH);
	if (!clean) throw new Refusal("Give the project a name.");
	if (data.projects.some((p) => !p.archived && p.id !== except && sameName(p.name, clean))) {
		throw new Refusal(`You already have a project called ${clean}.`);
	}
	return clean;
}

export function addProject(
	data: LocalData,
	name: string,
	id: string,
): { data: LocalData; id: string } {
	const clean = checkedName(data, name);
	// A name taken off the list and typed again is the same work.
	const former = data.projects.find((p) => p.archived && sameName(p.name, clean));
	if (former) {
		const projects = data.projects.map((p) =>
			p === former ? { ...p, name: clean, archived: false } : p,
		);
		return { data: { ...data, projects }, id: former.id };
	}
	const color = nextColor(data.projects.filter((p) => !p.archived).map((p) => p.color));
	const project = { id, name: clean, color, archived: false };
	return { data: { ...data, projects: [...data.projects, project] }, id };
}

export function renameProject(data: LocalData, id: string, name: string): LocalData {
	const clean = checkedName(data, name, id);
	return {
		...data,
		projects: data.projects.map((p) => (p.id === id ? { ...p, name: clean } : p)),
	};
}

export function removeProject(data: LocalData, id: string): LocalData {
	if (data.running?.projectId === id) throw new Refusal("Stop the timer first.");
	const used = data.sessions.some((s) => s.projectId === id);
	return {
		...data,
		projects: used
			? data.projects.map((p) => (p.id === id ? { ...p, archived: true } : p))
			: data.projects.filter((p) => p.id !== id),
	};
}

export function stop(data: LocalData, at: number, id: string): LocalData {
	const { running } = data;
	if (!running) return data;
	// A clock set back while the timer ran leaves nothing to record.
	if (at <= running.start) return { ...data, running: null };
	const session = { id, projectId: running.projectId, start: running.start, end: at };
	return { ...data, running: null, sessions: [...data.sessions, session] };
}

/** Start on a project, ending whatever runs. Starting the one running is no change. */
export function start(data: LocalData, projectId: string, at: number, id: string): LocalData {
	if (!data.projects.some((p) => p.id === projectId && !p.archived)) {
		throw new Refusal("That project is no longer on your list.");
	}
	if (data.running?.projectId === projectId) return data;
	return { ...stop(data, at, id), running: { projectId, start: at } };
}

/** The earliest a running timer can have begun: where the session before it ended, or
 * four hours back, since whoever forgot for longer has a day to put right and not a start. */
export function earliestStart(running: Running, sessions: Session[]): number {
	const ends = sessions.map((s) => s.end).filter((end) => end <= running.start);
	return Math.max(running.start - 4 * 3_600_000, ...ends);
}

/** The timer began before it was started. */
export function startEarlier(data: LocalData, at: number): LocalData {
	const { running } = data;
	if (!running) throw new Refusal("Nothing is running.");
	if (at >= running.start || at < earliestStart(running, data.sessions)) {
		throw new Refusal("It can only have started earlier, and after the session before it.");
	}
	return { ...data, running: { ...running, start: at } };
}

export function deleteSession(data: LocalData, id: string): LocalData {
	return { ...data, sessions: data.sessions.filter((s) => s.id !== id) };
}

/** The session `id` names, if it can have ended at `end`: earlier than it says, for a
 * timer that was left on. Never later: that would be time nobody measured. */
export function sessionToEnd(sessions: Session[], id: string, end: number): Session {
	const session = sessions.find((s) => s.id === id);
	if (!session) throw new Refusal("That session is no longer here.");
	if (end <= session.start || end > session.end) {
		throw new Refusal("A session can only end earlier than it does, and after it began.");
	}
	return session;
}

export function endSession(data: LocalData, id: string, end: number): LocalData {
	const session = sessionToEnd(data.sessions, id, end);
	return { ...data, sessions: data.sessions.map((s) => (s === session ? { ...s, end } : s)) };
}

/** Finished minutes per local day. */
export function minutesPerDay(sessions: Session[]): Record<string, number> {
	const days: Record<string, number> = {};
	for (const s of sessions) {
		const day = dayOf(s.start);
		days[day] = (days[day] ?? 0) + minutesBetween(s.start, s.end);
	}
	return days;
}

/** The project the timer was last on, if it can still be started. */
function lastProject(data: LocalData): string | null {
	const offered = (id: string) => data.projects.some((p) => p.id === id && !p.archived);
	if (data.running && offered(data.running.projectId)) return data.running.projectId;
	const last = data.sessions.findLast((s) => offered(s.projectId));
	return last?.projectId ?? data.projects.find((p) => !p.archived)?.id ?? null;
}

export function localView(data: LocalData, now: number): Omit<View, "notice"> {
	const from = weekOf(now, 1)[0] ?? dayOf(now);
	const recent = data.sessions
		.filter((s) => dayOf(s.start) >= from)
		.toSorted((a, b) => b.start - a.start);
	return {
		mode: "local",
		projects: data.projects.map(({ id, name, color }) => ({ id, name, color, organisation: null })),
		offered: data.projects.filter((p) => !p.archived).map((p) => p.id),
		running: data.running,
		sessions: recent,
		last: lastProject(data),
		asOf: now,
	};
}

const cell = (text: string) => (/[",\n\r]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text);

/** Every finished session, in the columns of the web app's own export. */
export function toCsv(data: LocalData): string {
	const names = new Map(data.projects.map((p) => [p.id, p.name]));
	const rows = data.sessions
		.toSorted((a, b) => a.start - b.start)
		.map((s) => [
			dayOf(s.start),
			cell(names.get(s.projectId) ?? "Unknown"),
			new Date(s.start).toISOString(),
			new Date(s.end).toISOString(),
			String(Math.floor(minutesBetween(s.start, s.end))),
		]);
	return [["date", "project", "start", "end", "duration_minutes"], ...rows]
		.map((row) => `${row.join(",")}\r\n`)
		.join("");
}
