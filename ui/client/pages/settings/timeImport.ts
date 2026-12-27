import { ApiError, apiErrorFrom, type Schemas } from "@/shared/api";
import { config } from "@/shared/config";
import { browserTimeZone } from "@/shared/lib";
import { sessionToken } from "@/shared/session";

/**
 * Another tracker's file of time entries, shown and brought along (docs/time-import.md).
 * The file goes to the API each time something is asked of it, since nothing keeps it
 * in between.
 */

export type TimeImportPreview = Schemas["TimeImportPreview"];
export type TimeImportProject = Schemas["TimeImportProject"];
export type TimeImportResult = Schemas["TimeImportResult"];

export type Destination = "existing" | "freelance" | "side_project" | "day_job" | "leave_out";

/** What the file can't say by itself: whose rows, and whether 03/04 is in April. */
export interface Reading {
	person: string | null;
	day_first: boolean | null;
}

export const NOTHING_SAID: Reading = { person: null, day_first: null };

const MAX_BYTES = 20 * 1024 * 1024;

async function send<T>(path: string, file: File, field: string, said: object): Promise<T> {
	if (file.size > MAX_BYTES)
		throw new Error("This file is over 20 MB. Export it a year at a time.");
	const body = new FormData();
	body.append("file", file);
	body.append(field, JSON.stringify(said));
	const token = sessionToken();
	const tz = encodeURIComponent(browserTimeZone());
	const res = await fetch(`${config.apiBaseUrl}/api/time-import${path}?tz=${tz}`, {
		method: "POST",
		headers: token ? { Authorization: `Bearer ${token}` } : {},
		body,
	});
	if (res.ok) return res.json();
	const error = await apiErrorFrom(res, token);
	if (error.statusCode === 404)
		throw new Error("This server is too old to read another tracker's file.");
	throw error;
}

export function previewTimeImport(file: File, reading: Reading): Promise<TimeImportPreview> {
	return send("/preview", file, "reading", reading);
}

export function importTime(
	file: File,
	choices: Reading & { projects: Record<string, Destination>; currency: string | null },
): Promise<TimeImportResult> {
	return send("", file, "choices", choices);
}

/** Whether some of it may have been written before it failed, and not refused as a whole. */
export function brokeOff(err: unknown): boolean {
	return !(err instanceof ApiError) || err.statusCode >= 500;
}

/** A project of the account it matches, else work for a client is freelance. */
export function firstGuess(project: TimeImportProject): Destination {
	if (project.existing) return "existing";
	return project.client ? "freelance" : "side_project";
}

/** What was chosen for it before, while that is still offered. */
export function keptOr(project: TimeImportProject, was: Destination | undefined): Destination {
	const offered = was === "existing" ? project.existing : !project.existing?.imported;
	return was && (was === "leave_out" || offered) ? was : firstGuess(project);
}

/** "03/04/2026" as the day it is with the day first, and with the month first. */
export function bothDays(unclear: string): { dayFirst: string; monthFirst: string } | null {
	const parts = unclear.split(/[./-]/).map(Number);
	if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
	const [a, b, c] = parts;
	const year = c < 100 ? 2000 + c : c;
	const day = (month: number, date: number) =>
		new Date(year, month - 1, date, 12).toLocaleDateString("en-US", {
			day: "numeric",
			month: "long",
			year: "numeric",
		});
	return { dayFirst: day(b, a), monthFirst: day(a, b) };
}

export function count(n: number, one: string, many = `${one}s`): string {
	return `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
}

/** What the file holds, in a sentence or two. */
export function describePreview(p: TimeImportPreview): string {
	const parts = [];
	if (p.already > 0)
		parts.push(
			`${count(p.already, "of them is", "of them are")} here already and won't be doubled.`,
		);
	parts.push(describeLeftOut(p));
	return parts.filter(Boolean).join(" ");
}

export function describeLeftOut(p: TimeImportPreview): string {
	if (p.left_out === 0) return "";
	return `${count(p.left_out, "row")} can't be taken: no length or name, a break, still running, in the future, or a date or time that can't be read.`;
}

/** Whether all its sessions came in before, so that there is nothing to choose. */
export function isHere(project: TimeImportProject): boolean {
	return project.already === project.sessions;
}

/** Whether choosing a currency bills it: a new freelance project, or one an earlier import
 * made and didn't bill, also when all its sessions are here. */
export function toBill(project: TimeImportProject, to: Destination): boolean {
	if (!project.client) return false;
	if (to === "existing") return project.existing?.unbilled === true;
	return to === "freelance" && !isHere(project);
}

/** Where the times of day come from, which a file may not say of every row. */
export function describeTimes(p: TimeImportPreview, zone: string): string {
	const read = `The times are read as those of a clock in ${zone}, where this browser is.`;
	const placed = "put one after another from 9:00, or earlier where they wouldn't fit.";
	if (p.without_times === 0) return read;
	if (p.without_times === p.sessions)
		return `This file says how long you worked and not when. Each day's sessions are ${placed}`;
	return `${read} For ${count(p.without_times, "session")} the file says how long you worked and not when. Those are ${placed}`;
}

/** What an import did. `billed` is how many projects it was asked to bill, which is all it
 * does where every session is here already. */
export function describeResult(r: TimeImportResult, billed: number): string {
	const nothingNew = r.sessions === 0 && r.projects === 0;
	if (nothingNew && billed === 0) return "Everything you chose was here already.";
	const made = [
		r.projects > 0 && count(r.projects, "new project"),
		r.clients > 0 && count(r.clients, "new client"),
	].filter(Boolean);
	const and = made.length > 0 ? `, with ${made.join(" and ")}` : "";
	if (nothingNew)
		return `Billed ${count(billed, "project to its client", "projects to their clients")}${and}`;
	return `Brought ${count(r.sessions, "session")} along${and}`;
}
