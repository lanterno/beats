/**
 * WhichHoursCount — the choice in the contract dialog: every project of the
 * organisation, from a day, or the contract's own alone. The day is asked only
 * where the contract began before today; otherwise it is the contract's first.
 */

import { useId } from "react";
import type { ManagedContract } from "@/entities/organisation";
import { cn, formatDateOnly } from "@/shared/lib";
import type { ReachPick } from "./reachChoice";
import { FIELD, LABEL, LEAD } from "./styles";

const OPTION = "flex items-start gap-2 text-[13px] font-medium text-foreground";

export function WhichHoursCount({
	organisationName,
	projectName,
	pick,
	onPick,
	first,
	allFrom,
	today,
	takenBy,
	partly,
	changedSince,
	balance,
	disabled,
}: {
	organisationName: string;
	projectName: string;
	pick: ReachPick;
	onPick: (pick: ReachPick) => void;
	/** The contract's first day; undefined while there is no contract. */
	first?: string;
	/** The day that all projects begin with when they are picked (`reachChoice`). */
	allFrom?: string;
	today: string;
	/** This person's contract that counts all their hours, on another project. */
	takenBy?: ManagedContract["reachTakenBy"];
	/** The contract has a term without weekly hours, which takes none from elsewhere. */
	partly: boolean;
	/** The first day before today that the pick changes, where it changes any. */
	changedSince?: string;
	/** What the pick does to the balance (`describeBalances`). */
	balance?: string;
	disabled: boolean;
}) {
	const id = useId();
	const asksDay = first !== undefined && (first < today || pick.from !== undefined);
	return (
		<fieldset disabled={disabled} className="space-y-1.5">
			<legend className={LABEL}>Which hours count</legend>
			<label className={OPTION}>
				<input
					type="radio"
					name={`${id}-reach`}
					checked={pick.all}
					disabled={takenBy !== undefined && !pick.all}
					aria-describedby={takenBy === undefined ? undefined : `${id}-taken`}
					onChange={() => onPick({ all: true, from: allFrom })}
					className="mt-0.5 shrink-0 accent-accent"
				/>
				All of {organisationName}'s projects
			</label>
			{asksDay && pick.all && (
				<label className="flex items-center gap-2 pl-6 text-[13px] font-medium text-foreground">
					From
					<input
						type="date"
						value={pick.from ?? first}
						min={first}
						onChange={(e) => onPick({ all: true, from: e.target.value })}
						className={cn(FIELD, "w-auto font-mono font-bold")}
					/>
				</label>
			)}
			<label className={OPTION}>
				<input
					type="radio"
					name={`${id}-reach`}
					checked={!pick.all}
					onChange={() => onPick({ all: false })}
					className="mt-0.5 shrink-0 accent-accent"
				/>
				Only {projectName}
			</label>
			{takenBy !== undefined && (
				<p id={`${id}-taken`} className={LEAD}>
					The contract on {takenBy.name} counts the hours on all projects from{" "}
					{formatDateOnly(takenBy.fromDay)}, except on a project with a contract of its own. To
					choose all here, set that contract to “Only {takenBy.name}” or give it a last day.
					{first === undefined &&
						` From this contract's first day, those on ${projectName} count here and no longer there.`}
				</p>
			)}
			{pick.all && (
				<p className={LEAD}>
					A project with a contract of its own keeps its hours.
					{first !== undefined &&
						pick.from !== undefined &&
						pick.from > first &&
						` Hours on the other projects from before ${formatDateOnly(pick.from)} do not count here.`}
					{partly && ` Under a term without weekly hours, only those on ${projectName} count.`}
				</p>
			)}
			{changedSince !== undefined && (
				<p className="text-[13px] leading-normal font-medium text-foreground">
					This changes the balance from {formatDateOnly(changedSince)} on, and marks any months
					approved since then.
				</p>
			)}
			<p
				role="status"
				className="text-[13px] leading-normal font-medium text-foreground empty:hidden"
			>
				{balance}
			</p>
			{first === undefined && <p className={LEAD}>This is saved with the contract.</p>}
		</fieldset>
	);
}
