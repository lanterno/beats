/**
 * Which hours an employer's contract counts, as the contract dialog asks it: what
 * is chosen before anybody picks, what a pick is on the wire, since when it
 * changes hours that were counted already and what that does to the balance (docs/organisations.md, decision 39).
 * Pure; the refusals are the API's.
 */

import type { ContractReach, ManagedContract, ReachBalances } from "@/entities/organisation";
import { formatSignedHours } from "@/entities/project";
import { earlierIso } from "@/shared/lib";

export interface ReachPick {
	/** All of the organisation's projects, or this one alone. */
	all: boolean;
	/** The day it begins, as typed; undefined is the contract's first day. */
	from?: string;
}

/** The contract as it stands: its first day and its last, where it has them. */
export interface ContractDates {
	first?: string;
	endedOn?: string;
}

/**
 * The day that all projects begin with when they are picked: the one stored, so
 * that picking them again changes nothing, else today for a contract that began
 * before it, so that nothing counted already changes. Undefined is its first day.
 */
export function allFrom(
	stored: ContractReach | null | undefined,
	first: string | undefined,
	today: string,
): string | undefined {
	if (stored) return toReach({ all: true, from: stored.fromDay }, first)?.fromDay;
	return first && first < today ? today : undefined;
}

/**
 * What stands before a pick: what is stored, but all projects for a contract still
 * to be written, from its first day, and for one the organisation takes over from
 * the member, from today. Not where another of the person's contracts counts them.
 */
export function initialPick(
	data: Pick<ManagedContract, "managed" | "reach" | "reachTakenBy">,
	{ first, endedOn }: ContractDates,
	today: string,
): ReachPick {
	if (data.reach) return { all: true, from: allFrom(data.reach, first, today) };
	if (data.reachTakenBy) return { all: false };
	if (!first) return { all: true };
	if (data.managed || (endedOn && endedOn < today)) return { all: false };
	return { all: true, from: allFrom(null, first, today) };
}

/** The pick as it is sent. A day at or before the contract's first is that first day. */
export function toReach({ all, from }: ReachPick, first?: string): ContractReach | null {
	if (!all) return null;
	return from && first && from > first ? { fromDay: from } : {};
}

export function sameReach(a: ContractReach | null, b: ContractReach | null): boolean {
	return (a === null) === (b === null) && a?.fromDay === b?.fromDay;
}

/** The first day before today whose hours the contract would count otherwise than now. */
export function changedSince(
	stored: ContractReach | null,
	next: ContractReach | null,
	first: string,
	today: string,
): string | undefined {
	if (sameReach(stored, next)) return undefined;
	const starts = [stored, next].flatMap((reach) => (reach ? [reach.fromDay ?? first] : []));
	const since = starts.reduce(earlierIso);
	return since < today ? since : undefined;
}

/** What the pick does to the balance; undefined where there is none to tell. A contract that is over has a final one. */
export function describeBalances(
	{ current, chosen }: ReachBalances,
	over: boolean,
): string | undefined {
	if (current === null || chosen === null) return undefined;
	const [before, after] = [current, chosen].map(formatSignedHours);
	const which = over ? "The final balance" : "Today's balance";
	return before === after
		? `${which} stays at ${after}.`
		: `${which} goes from ${before} to ${after}.`;
}
