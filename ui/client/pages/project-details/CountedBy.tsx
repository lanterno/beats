/**
 * A project whose hours the contract on another project counts, as an organisation
 * may let its contract do (docs/organisations.md, decision 39): the words for it,
 * with the way to the page that keeps the balance.
 */

import { Link } from "react-router";
import { butNotKept, type CountedBy } from "@/entities/project";
import { plainDate } from "./dates";
import { LINKISH } from "./styles";

/** The project with the contract, in a sentence: a link while the person is on it and has its page. */
export function CountingProject({ countedBy }: { countedBy: CountedBy }) {
	if (!countedBy.assigned) return countedBy.name;
	return (
		<Link to={`/project/${countedBy.projectId}`} className={`${LINKISH} text-[length:inherit]`}>
			{countedBy.name}
		</Link>
	);
}

/** "Since Dec 27, 2026, hours here count towards your contract on Harbour Books." */
export function HoursCountOn({ countedBy, todayIso }: { countedBy: CountedBy; todayIso: string }) {
	return (
		<span>
			{countedBy.fromDay <= todayIso ? "Since" : "From"} {plainDate(countedBy.fromDay)}, hours here
			count towards your contract on <CountingProject countedBy={countedBy} />
			{butNotKept(countedBy)}.
		</span>
	);
}
