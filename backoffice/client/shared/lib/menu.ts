/**
 * Every page there is to go to, once: the menu, the phone's strip and ⌘K all
 * read it (docs/backoffice.md § The pages, The menu).
 */

/** What an entry's badge counts. Today's is what is the operator's to do, as
 * its sentence and its list say it. Jobs are those unfinished; done ones are
 * history and belong on their page. */
export type Badge = "yours" | "jobs" | "plan";

export interface Entry {
	to: string;
	label: string;
	badge?: Badge;
}

/** Those without a label stand first, alone. */
export const GROUPS: ReadonlyArray<{ label?: string; items: readonly Entry[] }> = [
	{ items: [{ to: "/", label: "Today", badge: "yours" }] },
	{
		label: "Marketing and sales",
		items: [
			{ to: "/plan", label: "Plan", badge: "plan" },
			{ to: "/results", label: "Results" },
		],
	},
	{
		label: "Customers",
		items: [
			{ to: "/people", label: "People" },
			{ to: "/organisations", label: "Organisations" },
		],
	},
	{
		label: "Run",
		items: [
			{ to: "/releases", label: "Releases" },
			{ to: "/capacity", label: "Capacity and cost" },
			{ to: "/trust", label: "Limits and abuse" },
		],
	},
];

/** The pages opened now and then, one entry until somebody opens it. */
export const RECORDS: readonly Entry[] = [
	{ to: "/jobs", label: "Jobs and windows", badge: "jobs" },
	{ to: "/compliance", label: "Privacy and compliance" },
	{ to: "/audit", label: "Audit log" },
	{ to: "/runbooks", label: "Runbooks" },
	{ to: "/access", label: "Who can get in" },
];

export const PAGES: readonly Entry[] = [...GROUPS.flatMap(({ items }) => items), ...RECORDS];

/** Whether an entry is the page shown, or the one it was opened from: an
 * account's page is under People, at an address of its own. */
export const isUnder = (entry: Entry, pathname: string): boolean =>
	pathname === entry.to ||
	(entry.to !== "/" && pathname.startsWith(`${entry.to}/`)) ||
	(entry.to === "/people" && pathname.startsWith("/accounts/"));
