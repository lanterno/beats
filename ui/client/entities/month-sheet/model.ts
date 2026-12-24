import type { SheetDay } from "./queries";

const minutes = new Map<string, Intl.DateTimeFormat>();

/** "08:30", on the clock of the sheet's own timezone and never the reader's. */
export function minuteIn(timezone: string, instant: string): string {
	let format = minutes.get(timezone);
	if (!format) {
		format = new Intl.DateTimeFormat("en-GB", {
			timeZone: timezone,
			hour: "2-digit",
			minute: "2-digit",
			hourCycle: "h23",
		});
		minutes.set(timezone, format);
	}
	return format.format(new Date(instant));
}

/** Two decimals as in the CSV, blank for a figure the day has none of. */
export function hoursCell(value: number | null): string {
	return value === null ? "" : (value + 0).toFixed(2);
}

/** A balance, or what moved one: "+3.50", "−3.50", "0.00". */
export function signedHours(value: number | null): string {
	if (value === null) return "";
	const text = Math.abs(value).toFixed(2);
	if (text === "0.00") return text;
	return value > 0 ? `+${text}` : `−${text}`;
}

const DAY_OFF: Record<NonNullable<SheetDay["absence"]>, string> = {
	vacation: "vacation",
	sick: "sick",
	other: "day off",
};

/** Why a day owed less: the holiday's name, or the day off and whether it was half of one. */
export function dayOffText(day: Pick<SheetDay, "holiday" | "absence" | "half_day">): string {
	if (day.holiday) return day.holiday;
	if (!day.absence) return "";
	const word = DAY_OFF[day.absence];
	return day.half_day ? `half day, ${word}` : word;
}
