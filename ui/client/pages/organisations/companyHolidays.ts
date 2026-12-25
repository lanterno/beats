/** The company-holidays dialog's words for how many people, and who is left out. */

import type { CompanyHolidays } from "@/entities/organisation";

/** "1 person", "5 people". */
export function peopleCount(n: number): string {
	return n === 1 ? "1 person" : `${n} people`;
}

function names(people: CompanyHolidays["leftOut"]): string {
	const known = people.flatMap((p) => (p.name ? [p.name] : []));
	const unnamed = people.length - known.length;
	if (unnamed > 0) known.push(known.length > 0 ? `${unnamed} more` : peopleCount(unnamed));
	return known.length < 2
		? known.join("")
		: `${known.slice(0, -1).join(", ")} and ${known[known.length - 1]}`;
}

/**
 * "Left out: Nour and Omar, whose contracts the organisation does not manage;
 * Lina, who has no contract." — or null when nobody is.
 */
export function leftOutSentence(leftOut: CompanyHolidays["leftOut"]): string | null {
	const own = leftOut.filter((p) => p.hasContract);
	const none = leftOut.filter((p) => !p.hasContract);
	const parts = [];
	if (own.length > 0) {
		parts.push(
			`${names(own)}, whose ${own.length === 1 ? "contract" : "contracts"} the organisation does not manage`,
		);
	}
	if (none.length > 0) {
		parts.push(`${names(none)}, who ${none.length === 1 ? "has" : "have"} no contract`);
	}
	return parts.length > 0 ? `Left out: ${parts.join("; ")}.` : null;
}
