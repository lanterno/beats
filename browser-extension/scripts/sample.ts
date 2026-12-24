/** A believable week, and the one before it, kept in the browser, for the stores' pictures. */

import { startOfDay, weekOf } from "../src/lib/time.ts";
import type { Stored } from "../src/messages.ts";
import { PROJECT_COLORS } from "../src/tracker/colors.ts";

const HOUR = 3_600_000;

export function sample(now: number): Stored {
	const names = ["Website redesign", "Client calls", "Thesis", "Invoices"];
	const projects = names.map((name, i) => ({
		id: `p${i}`,
		name,
		color: PROJECT_COLORS[i] ?? PROJECT_COLORS[0],
		archived: false,
	}));
	const daysAgo = weekOf(now).filter((day) => Date.parse(`${day}T12:00`) < startOfDay(now)).length;
	let id = 0;
	const session = (day: number, project: number, from: number, hours: number) => {
		const start = startOfDay(now, -day) + from * HOUR;
		return { id: `s${id++}`, projectId: `p${project}`, start, end: start + hours * HOUR };
	};
	const past = [3.2, 4.6, 2.4, 5.1, 3.8, 1.2].slice(0, daysAgo);
	const week = weekOf(now).length;
	const before = [4.1, 5.4, 3.6, 4.8, 2.9];
	return {
		local: {
			projects,
			sessions: [
				...before.flatMap((hours, i) => [
					session(daysAgo + week - i, (i + 2) % 3, 9, hours * 0.55),
					session(daysAgo + week - i, i % 2, 13.5, hours * 0.45),
				]),
				...past.flatMap((hours, i) => [
					session(daysAgo - i, i % 3, 9, hours * 0.6),
					session(daysAgo - i, (i + 1) % 3, 14, hours * 0.4),
				]),
				session(0, 1, 8.5, 0.75),
				session(0, 0, 9.5, 1.6),
			],
			running: { projectId: "p2", start: now - 1.24 * HOUR },
		},
	};
}
