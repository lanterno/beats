/**
 * Project Domain Types
 * Pure domain types with no external dependencies.
 */

/**
 * A per-week or date-range override of a project's weekly goal.
 */
export interface GoalOverride {
	weekOf?: string; // ISO date string of Monday, for one-off
	effectiveFrom?: string; // ISO date string, for permanent
	weeklyGoal: number | null; // null = no goal for this window
	goalType?: "target" | "cap";
	note?: string;
}

/** What a project is to the person tracking it. A contract is read only on a day job. */
export type ProjectKind = "day_job" | "freelance" | "side_project";

/**
 * The organisation that owns a project, as its member sees it on the
 * project (docs/organisations.md): enough to mark it in a list, and the
 * day before which a member who connected it kept their rows to themselves.
 * On such a project the name, colour, kind, description, repository, category
 * and archive flag are the organisation's to change; the goal, the local
 * repo paths and the contract stay the member's.
 */
export interface ProjectOrganisation {
	id: string;
	name: string;
	logoUrl?: string;
	/**
	 * When the member was last put on it, an ISO datetime. No line between their
	 * hours and the organisation's: a day logged from before it is shared too.
	 */
	sharedFrom: string;
	/**
	 * Only on a project the member connected: the local day before which their rows
	 * stay theirs alone (decision 7). Without it every hour on the project is shared.
	 */
	privateBefore?: string;
	/** The same line as the instant it is, an ISO datetime: within that day where they shared from "now". */
	privateBeforeAt?: string;
	/** Stage 3: the contract, absences and adjustments are the employer's to write. */
	contractManaged: boolean;
	/**
	 * The contract on this project counts the member's hours on the organisation's
	 * other projects too, from `fromDay` or, without one, from its first day
	 * (docs/organisations.md, decision 39).
	 */
	reach?: { fromDay?: string };
	/** The contract on another project that counts the hours on this one. */
	countedBy?: CountedBy;
}

/** Whose contract counts a project's hours, and the day since which it does or will. */
export interface CountedBy {
	projectId: string;
	name: string;
	fromDay: string; // YYYY-MM-DD
	/** Where the person kept hours back from after `fromDay`: the day before which those lie. */
	keptBefore?: string; // YYYY-MM-DD
	/** Still on that project: once they are not, it has no page and takes no month of theirs. */
	assigned: boolean;
}

/**
 * How a contract term states the hours it owes. `full_time` and `part_time`
 * owe `fullTimeHours × percentage`; `custom` states `weeklyHours` outright;
 * `objective` owes nothing and has no balance (the personal goal applies).
 */
export type ScheduleType = "full_time" | "part_time" | "custom" | "objective";

/** One stretch of a contract, from `effectiveFrom` until the next term takes over. */
export interface ContractTerm {
	effectiveFrom: string; // YYYY-MM-DD, any weekday
	scheduleType: ScheduleType;
	fullTimeHours?: number; // basis for the time-based types
	percentage?: number; // fraction in (0, 1]; 1 for full_time
	weeklyHours?: number; // custom only
	note?: string;
}

/** A day off the employer gives that the region's calendar does not. */
export interface CompanyHoliday {
	date: string; // YYYY-MM-DD
	name: string;
}

/** What becomes of the vacation days left at the end of a year. */
export type CarryOver = "all" | "capped" | "none";

/**
 * The vacation days a day job gives, in days for a five-day week (a 4-day
 * week with 20 days is 25), every figure a whole or half day. Counting
 * starts on `openingOn` with `openingDays` left for the rest of that year;
 * nothing before it is counted.
 */
export interface VacationEntitlement {
	daysPerYear: number;
	carryOver: CarryOver;
	/** With `capped` only: how many unused days carry into the next year. */
	carryOverMaxDays?: number;
	openingOn: string; // YYYY-MM-DD, inside the contract's dates
	openingDays: number; // may be negative
}

/**
 * One calendar year of a day job's vacation entitlement, as the API works
 * it out (GET /{id}/vacation), in whole or half days.
 */
export interface VacationYear {
	year: number;
	/** The year's share of the entitlement; null in the opening year. */
	accrued: number | null;
	/** What the year before left after the carry-over rule; negative for a deficit. */
	carriedIn: number;
	available: number;
	/** The vacation days in the year that cost a day, past and planned. */
	booked: number;
	/** Negative when overdrawn. */
	remaining: number;
}

/** A day job's terms as they changed over time, plus what frames them. */
export interface Contract {
	/** In ascending order of effectiveFrom, never empty. */
	terms: ContractTerm[];
	holidayCountry?: string; // ISO 3166-1 alpha-2, e.g. "CH"
	holidaySubdivision?: string; // ISO 3166-2 part, e.g. "ZH"
	/** Hours banked (or owed, if negative) before Beats started counting. */
	openingBalanceHours: number;
	/** Freezes the balance from this day on. */
	endedOn?: string;
	/**
	 * The employer's own days off, and the region holidays it does not give —
	 * a date there that matches no region holiday does nothing. Required, not
	 * optional: every write sends the whole contract, and a list sent empty
	 * clears what is stored.
	 */
	companyHolidays: CompanyHoliday[];
	holidaysNotGiven: string[]; // YYYY-MM-DD
	/** Absent when no entitlement is tracked; every write sends it, null for none. */
	vacation?: VacationEntitlement;
}

/** An absence as the week route reports it on a day: what kind, and whether half of it. */
export interface ContractDayAbsence {
	type: "vacation" | "sick" | "other";
	halfDay: boolean;
	note?: string;
}

/** One day of a week against the contract. */
export interface ContractDay {
	date: string; // YYYY-MM-DD
	/** Hours the contract owed on this day, after its holiday or absence; 0 on a weekend. */
	expected: number;
	/** Hours worked, by the local day each beat started on. */
	worked: number;
	/** The part of `worked` on the organisation's other projects; absent when none. */
	workedElsewhere?: number;
	holiday?: string; // the holiday's name
	absence?: ContractDayAbsence;
}

/**
 * One week of a day job against its contract. `expected`, `remaining` and
 * `balance` are undefined — not 0 — when no time-based term is in force
 * (an objective term, a week before the contract); 0 means the contract
 * owed nothing by circumstance. `balance` is as of today whatever week
 * this is.
 */
export interface ContractWeek {
	weekOf: string; // the Monday, YYYY-MM-DD
	expected?: number;
	worked: number;
	/** The part of `worked` on the organisation's other projects; absent when none. */
	workedElsewhere?: number;
	remaining?: number;
	balance?: number;
	/**
	 * The proof of `balance`: `balanceOpening + balanceWorked −
	 * balanceExpectedThrough + balanceAdjusted`, as of `balanceAsOf` (today;
	 * the expectation is charged through yesterday, today's hours and today's
	 * adjustment count as they happen). All five undefined exactly when
	 * `balance` is. Each is rounded on its own, so the sum can differ from
	 * `balance` by up to 0.025.
	 */
	balanceAsOf?: string; // YYYY-MM-DD
	balanceOpening?: number;
	balanceWorked?: number;
	balanceExpectedThrough?: number;
	balanceAdjusted?: number;
	/** Monday to Sunday, in order. */
	days: ContractDay[];
}

/** Why a weekday of a ledger week owed less than its term. */
export type LedgerNoteKind = "vacation" | "sick" | "other" | "holiday";

/** One weekday of a ledger week that owed less than its term: an absence or a named holiday. */
export interface LedgerNote {
	date: string; // YYYY-MM-DD, Monday to Friday
	kind: LedgerNoteKind;
	/** Half of the day off; always false on a holiday. */
	halfDay: boolean;
	/** The holiday's name; absent on an absence. */
	name?: string;
}

/** How a balance adjustment moves the balance at the start of its day. */
export type AdjustmentKind = "delta" | "reset" | "cap";

/**
 * A balance adjustment as its ledger week carries it: a signed `delta` of
 * `hours`, a `reset` to `hours`, or a `cap` at `hours`. `applied` is the API's
 * figure for what it actually moved the balance by — the hours of a delta,
 * the target less that morning's balance for a reset, what a cap took off.
 */
export interface LedgerAdjustment {
	id: string;
	date: string; // YYYY-MM-DD, any day of the week
	kind: AdjustmentKind;
	hours: number;
	note?: string;
	applied: number;
}

/**
 * One week of the ledger (GET /ledger). The wire's nulls stay null here:
 * each is a figure in its own right, not a field that may be missing.
 *
 * - `effectiveGoal`: the goal the API resolves for the Monday — the term's
 *   nominal hours on a week the contract governs, else the personal goal or
 *   its override; null when nothing sets one (an override saying "no goal").
 * - `contractExpected`: what the contract expects after holidays and absences;
 *   null when nothing time-based governs the week (before the first term, an
 *   objective or 0 h term, any other kind of project), 0 when it owed nothing
 *   by circumstance (a week of vacation, after the contract ended).
 * - `contractWorked`, `contractDays`: what stands against `contractExpected`,
 *   with the hours the contract counts on other projects; absent when that is
 *   null, and on an older API. `worked` and `days` are the project's own.
 *   Read them through `countedHours` and `countedDays`.
 * - `balanceEnd`: the balance at the close of the week's Sunday, before
 *   Monday's adjustment. Null on the current week (the standing carries
 *   today's) and whenever `contractExpected` is null: one rule for the row.
 *   After the contract ended every week repeats the frozen final balance,
 *   moved only by an adjustment after the end.
 * - `balanceMoved`: what the week's work and expectation moved the balance
 *   by — the close less the one before, less the adjustments between; on
 *   the contract's first close, from the opening balance. Null exactly when
 *   `balanceEnd` is.
 * - `days`: seven entries, Monday to Sunday, hours worked by the local day
 *   each beat started on, a running timer included.
 * - `notes`: weekdays only, by date, a holiday before an absence on the same day.
 * - `adjustments`: the balance adjustments dated in the week, weekends
 *   included, by date.
 */
export interface LedgerWeek {
	weekOf: string; // the Monday, YYYY-MM-DD
	worked: number;
	days: number[];
	effectiveGoal: number | null;
	effectiveGoalType: "target" | "cap";
	effectiveGoalOverridden: boolean;
	contractExpected: number | null;
	contractWorked?: number;
	contractDays?: number[];
	balanceEnd: number | null;
	balanceMoved: number | null;
	notes: LedgerNote[];
	adjustments: LedgerAdjustment[];
}

/** The balance as of today and the three terms that move it, since the contract started. */
export interface LedgerTotals {
	expected: number;
	worked: number;
	adjusted: number;
	balance: number;
}

/**
 * The last N weeks of a project, newest first, the current week included.
 * `since` is the contract's first day; `totals` is null whenever the week
 * route's `balance` would be — no contract, or none that owes hours today.
 * `endedBalance` is the close on the contract's `endedOn` once that day has
 * passed, before any settlement after it; null otherwise, the last day
 * itself included, since its hours still count.
 */
export interface Ledger {
	since: string | null;
	totals: LedgerTotals | null;
	endedBalance: number | null;
	/**
	 * The Monday of the week the project begins in: the weeks before it are no
	 * missed goals (`countedWeeks`). Absent on an older API.
	 */
	firstWeek?: string;
	weeks: LedgerWeek[];
}

/**
 * One holiday of the contract: a region's public holiday or the employer's
 * own. `given` is false only for a region holiday the employer does not
 * give, which the API lists only when asked (`includeNotGiven`).
 */
export interface Holiday {
	date: string; // YYYY-MM-DD
	name: string;
	source: "region" | "company";
	given: boolean;
}

/** One public holiday of a region, as the region gives it: no contract's changes. */
export interface RegionHoliday {
	date: string; // YYYY-MM-DD
	name: string;
}

/** One country in the region picker, with the subdivisions that change its calendar. */
export interface HolidayRegion {
	code: string;
	name: string;
	subdivisions: { code: string; name: string }[];
}

export interface Project {
	id: string;
	name: string;
	description?: string;
	color: string;
	archived: boolean;
	weeklyGoal?: number; // Weekly goal in hours
	goalType?: "target" | "cap";
	goalOverrides: GoalOverride[];
	/** GitHub repo in "owner/repo" format for commit correlation. */
	githubRepo?: string;
	/** Activity category — fuels the daemon's flow_score category_fit matcher. */
	category?: string;
	/** Absolute paths of local folders the daemon offers a timer in; it starts none itself. */
	autostartRepos: string[];
	kind: ProjectKind;
	/** Only on a day job; a day job may still lack one ("leave first, contract later"). */
	contract?: Contract;
	/** Set when an organisation owns the project; absent on a personal one. */
	organisation?: ProjectOrganisation;
}

export interface ProjectWithDuration extends Project {
	totalMinutes: number;
	weeklyMinutes: number;
	/** number = goal applies; null = override says "no goal"; undefined = unknown */
	effectiveGoal?: number | null;
	effectiveGoalType?: "target" | "cap";
	/** True iff a goal override resolves for the current week */
	effectiveGoalOverridden?: boolean;
	/**
	 * The current week against the contract, on a day job that has one
	 * (see ContractWeek for what undefined means). `contractWorked` is the
	 * contract's figure — every beat by local day, a running timer included —
	 * where `weeklyMinutes` is the personal goal's: completed beats by UTC day.
	 */
	contractExpected?: number;
	contractWorked?: number;
	contractRemaining?: number;
	/** Running balance against the contract as of today: over if positive, owed if negative. */
	balance?: number;
	/** ISO timestamp of the project's most recent beat — drives the
	 *  /projects index page's "last tracked" column (P3.0). */
	lastTrackedAt?: string;
}
