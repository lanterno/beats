/**
 * The public holidays, out of `holidays.json`. LifePete's own code writes that file and
 * says how it is packed (`api/scripts/dump_obsidian.py`).
 */
import packed from "./holidays.json" with { type: "json" };

type Rows = Record<string, string | undefined>;
type Name = string | [en: string, de: string];
interface Country {
	names: Name[];
	all: Rows;
	regions: [code: string, name: string, rows: Rows][];
}

const COUNTRIES = packed.countries as unknown as Record<string, Country | undefined>;
export const COUNTRY_CODES = Object.keys(COUNTRIES);

export const regionsOf = (country: string) =>
	(COUNTRIES[country]?.regions ?? []).map(([code, name]) => ({ code, name }));

/** The first day anybody can count from, so that no holiday behind it is missing. */
export const FIRST_DAY = `${packed.first}-01-01`;

export const holidaysKnown = (day: string) => {
	const year = Number(day.slice(0, 4));
	return year >= packed.first && year <= packed.last;
};

/** The place in `names` of each holiday of a year, by "MM-DD". */
const years = new Map<string, Map<string, number>>();

function yearOf(country: string, region: string, year: string): Map<string, number> {
	const key = `${country}/${region}/${year}`;
	let found = years.get(key);
	if (!found) {
		found = new Map();
		const own = COUNTRIES[country]?.regions.find(([code]) => code === region)?.[2];
		// A region's own come second: they add to the country's, or take away.
		for (const row of [COUNTRIES[country]?.all[year], own?.[year]]) {
			for (const [, month, day, at] of row?.matchAll(/(..)(..)(..)/g) ?? []) {
				if (at === "--") found.delete(`${month}-${day}`);
				else found.set(`${month}-${day}`, Number.parseInt(at!, 36));
			}
		}
		years.set(key, found);
	}
	return found;
}

/** The holiday's name, or null on any other day. */
export function holidayOn(
	country: string,
	region: string,
	day: string,
	language = "en",
): string | null {
	const at = yearOf(country, region, day.slice(0, 4)).get(day.slice(5));
	if (at === undefined) return null;
	const name = COUNTRIES[country]!.names[at]!;
	return typeof name === "string" ? name : name[language === "de" ? 1 : 0];
}
