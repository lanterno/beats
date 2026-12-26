/**
 * The hours as they stand in a month's note: a code block with a line for each day.
 *
 *     ```work-hours
 *     2026-12-21 08:00-12:00 12:30-17:10
 *     2026-12-22 vacation
 *     2026-12-23 08:00-12:00 sick half
 *     2026-12-24 08:15-
 *     ```
 *
 * A span without an end is the clock running. What surrounds the block is the person's,
 * and a line that cannot be read is said and left alone, never counted and never dropped.
 */
import { type Day, isDay, type Off, OFFS, type Span } from "./model.ts";

export const BLOCK = "work-hours";

export interface Unread {
	/** Its place in the note, the first being 1. */
	line: number;
	text: string;
}

export interface Read {
	days: Map<string, Day>;
	unread: Unread[];
}

/** The line that a change is for cannot be read, so changing it would lose what it says. */
export class UnreadDay extends Error {
	readonly line: Unread;
	constructor(line: Unread) {
		super(line.text);
		this.line = line;
	}
}

export const clockText = (minutes: number) =>
	`${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;

/** Minutes since midnight, or null for no time of the clock. */
export function readClock(text: string): number | null {
	const [, hours, minutes] = /^(\d{1,2}):(\d\d)$/.exec(text) ?? [];
	if (hours === undefined || Number(hours) > 23 || Number(minutes) > 59) return null;
	return Number(hours) * 60 + Number(minutes);
}

function readLine(text: string): [date: string, day: Day] | null {
	const [date, ...words] = text
		.trim()
		// Spaces around a dash, and the longer dashes that phones and text tools put in.
		.replace(/(:\d\d)(?:\s+[-–—]\s+|[–—])(?=\d?\d:\d\d)/g, "$1-")
		.replace(/(:\d\d)\s*[–—](?=\s|$)/g, "$1-")
		.split(/\s+/);
	if (!date || !isDay(date) || !words.length) return null;
	const day: Day = { spans: [] };
	for (const word of words) {
		const [from, to, more] = word.split("-");
		const start = readClock(from!);
		if (start !== null && to !== undefined && more === undefined) {
			const end = to === "" ? null : readClock(to);
			if (to !== "" && end === null) return null;
			// Nothing, or a whole day? The two would differ by a day's work.
			if (end === start) return null;
			day.spans.push({ from: start, to: end });
		} else if (word === "half" && !day.half) {
			day.half = true;
		} else if (OFFS.includes(word as Off) && !day.off) {
			day.off = word as Off;
		} else {
			return null;
		}
	}
	return day.half && !day.off ? null : [date, day];
}

function writeLine(date: string, { spans, off, half }: Day): string | null {
	const words = [...spans]
		.sort((a, b) => a.from - b.from)
		.map(({ from, to }: Span) => `${clockText(from)}-${to === null ? "" : clockText(to)}`);
	if (off) words.push(off);
	if (off && half) words.push("half");
	return words.length ? [date, ...words].join(" ") : null;
}

/** What stands before a line in a quote, a callout or a list. */
const PREFIX = /^(?:\s|>|[-*+]\s|\d+[.)]\s)*/;
const FENCE = /^(`{3,}(?=[^`]*$)|~{3,})\s*(.*?)\s*$/;

interface Blocks {
	/** The line the first block opens on. */
	opened: number | null;
	/** The lines inside the blocks. */
	indexes: number[];
	/** The mark of a block, of whatever kind, that nothing closes. */
	open: string | null;
}

function inside(lines: string[]): Blocks {
	let opened: number | null = null;
	const indexes: number[] = [];
	let fence: { mark: string; ours: boolean } | null = null;
	for (const [at, line] of lines.entries()) {
		const [, mark, info] = FENCE.exec(line.replace(PREFIX, "")) ?? [];
		if (fence) {
			if (mark?.startsWith(fence.mark) && !info) fence = null;
			else if (fence.ours) indexes.push(at);
		} else if (mark) {
			fence = { mark, ours: info === BLOCK };
			if (fence.ours) opened ??= at;
		}
	}
	return { opened, indexes, open: fence?.mark ?? null };
}

/** A line of a block without its place in a quote. */
const bare = (line: string) => line.replace(/^[\s>]+/, "").trimEnd();

function readLines(lines: string[], indexes: number[], month: string): Read {
	const read: Read = { days: new Map(), unread: [] };
	for (const at of indexes) {
		const text = bare(lines[at]!);
		if (!text) continue;
		const found = readLine(text);
		// A day of another month, or one written twice, would be counted wrong.
		if (found?.[0].startsWith(`${month}-`) && !read.days.has(found[0])) read.days.set(...found);
		else read.unread.push({ line: at + 1, text });
	}
	return read;
}

const linesOf = (note: string) => note.split(/\r?\n/);

export function readNote(note: string, month: string): Read {
	const lines = linesOf(note);
	return readLines(lines, inside(lines).indexes, month);
}

export const emptyNote = () => `\`\`\`${BLOCK}\n\`\`\`\n`;

/** The note with one day changed and everything else as it was. */
export function editNote(
	note: string,
	date: string,
	change: (day: Day | undefined) => Day | null,
): string {
	const month = date.slice(0, 7);
	const lines = linesOf(note);
	const { opened, indexes, open } = inside(lines);
	const { days, unread } = readLines(lines, indexes, month);
	const stuck = unread.find(({ text }) => text.startsWith(date));
	if (stuck) throw new UnreadDay(stuck);
	const day = change(days.get(date));
	const line = day && writeLine(date, day);
	const textAt = (index: number) => bare(lines[index]!);
	const at = indexes.find((index) => textAt(index).startsWith(date));
	if (line && opened === null) {
		while (lines.length && !lines[lines.length - 1]!.trim()) lines.pop();
		// Behind a block that nobody closed, ours would be a part of it.
		if (open) lines.push(open);
		if (lines.length) lines.push("");
		lines.push(`\`\`\`${BLOCK}`, line, "```", "");
	} else if (at !== undefined) {
		const before = lines[at]!.slice(
			0,
			lines[at]!.length - lines[at]!.replace(/^[\s>]+/, "").length,
		);
		lines.splice(at, 1, ...(line ? [before + line] : []));
	} else if (line) {
		const later = indexes.find(
			(index) => isDay(textAt(index).slice(0, 10)) && textAt(index) > date,
		);
		const last = indexes.findLast((index) => textAt(index));
		// In a quote or a list the block's own place there, without the list's mark.
		const before = PREFIX.exec(lines[opened!]!)![0].replace(/[^\s>]/g, " ");
		lines.splice(later ?? (last ?? opened!) + 1, 0, before + line);
	}
	const edited = lines.join(note.includes("\r\n") ? "\r\n" : "\n");
	if (readNote(edited, month).days.has(date) !== (line !== null)) {
		throw new Error(`${date} would not be read back from its note`);
	}
	return edited;
}
