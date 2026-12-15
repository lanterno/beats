import type { Schemas } from "@/shared/api";

type Counts = Schemas["ImportCounts"];
type LaterCounts =
	| "clients"
	| "project_billing"
	| "billable_overrides"
	| "billing_budgets"
	| "assistant_notes";

/**
 * What this page reads of `POST /api/export/import`'s answer. The SPA and
 * the API ship on their own: an API older than the 1.2 backup answers
 * without clients, project billing or billable marks, one older than 1.3
 * without billing budgets, and one older than 1.4 without assistants' notes.
 */
export type ImportResult = Pick<Schemas["ImportResponse"], "skipped"> & {
	imported: Omit<Counts, LaterCounts> & Partial<Pick<Counts, LaterCounts>>;
};

export interface ImportSummary {
	/** What the import wrote. */
	message: string;
	/** What it left out, or null when it left nothing out. */
	leftOut: string | null;
}

function count(n: number, one: string, many: string): string {
	return `${n} ${n === 1 ? one : many}`;
}

function timeOff(n: number): string {
	return `time off on ${count(n, "day", "days")}`;
}

function assistantsNotes(n: number): string {
	return count(n, "assistant's note", "assistants' notes");
}

/** Each kind of record an import can leave out, in words and in the order they are said. */
const SKIPPED: [ImportResult["skipped"][number]["collection"], (n: number) => string][] = [
	["projects", (n) => count(n, "project", "projects")],
	["beats", (n) => count(n, "session", "sessions")],
	["absences", timeOff],
	["balance_adjustments", (n) => count(n, "balance adjustment", "balance adjustments")],
	["assistant_notes", assistantsNotes],
];

function listed(parts: string[]): string {
	if (parts.length < 2) return parts.join("");
	return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

/**
 * The toast after a backup import. Time off, adjustments, clients, project
 * billing, billable marks, billing budgets and assistants' notes are named
 * only when there are some, so a backup without a day job or a client reads as
 * it always did. A record the import left out is one the account would not
 * take now (an organisation's project and what is on it, a session still
 * running while another runs, time off on a project that is no longer a day
 * job, a note on a session that is gone), and the toast says so, rather than
 * the import reading as complete.
 */
export function describeImport({ imported, skipped }: ImportResult): ImportSummary {
	const parts = [
		count(imported.projects, "project", "projects"),
		count(imported.beats, "session", "sessions"),
	];
	if (imported.absences > 0) parts.push(timeOff(imported.absences));
	if (imported.balance_adjustments > 0)
		parts.push(count(imported.balance_adjustments, "balance adjustment", "balance adjustments"));
	const clients = imported.clients ?? 0;
	const billed = imported.project_billing ?? 0;
	const marks = imported.billable_overrides ?? 0;
	const budgets = imported.billing_budgets ?? 0;
	if (clients > 0) parts.push(count(clients, "client", "clients"));
	if (billed > 0) parts.push(`billing for ${count(billed, "project", "projects")}`);
	if (marks > 0) parts.push(count(marks, "billable mark", "billable marks"));
	if (budgets > 0) parts.push(count(budgets, "budget", "budgets"));
	const notes = imported.assistant_notes ?? 0;
	if (notes > 0) parts.push(assistantsNotes(notes));

	const leftOut: string[] = [];
	for (const [collection, inWords] of SKIPPED) {
		const n = skipped.filter((s) => s.collection === collection).length;
		if (n > 0) leftOut.push(inWords(n));
	}

	return {
		message: `Imported ${listed(parts)}`,
		leftOut:
			leftOut.length > 0 ? `Left out ${listed(leftOut)} that your account can't take now.` : null,
	};
}
