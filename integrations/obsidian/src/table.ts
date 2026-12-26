/** The rows that the week in the sidebar and the month in its note have in common. */
import { DayModal } from "./day-modal.ts";
import { holidayOn } from "./calendar.ts";
import type WorkHoursPlugin from "./main.ts";
import { type Day, owed, worked } from "./model.ts";
import { clockText } from "./note.ts";
import { dayName, LANGUAGE, length, shortDay, WORDS } from "./words.ts";

/** "08:00–12:00, 12:30–", and what else there is to say of the day. */
export function drawHours(cell: HTMLElement, plugin: WorkHoursPlugin, date: string, day?: Day) {
	const { contract } = plugin.settings;
	const spans = day?.spans ?? [];
	if (spans.length) {
		const line = cell.createDiv();
		for (const [at, { from, to }] of spans.entries()) {
			if (at) line.appendText(" ");
			const text = `${clockText(from)}–${to === null ? "" : clockText(to)}`;
			line.createSpan({
				cls: "work-hours-unbroken",
				text: at < spans.length - 1 ? `${text},` : text,
			});
		}
	}
	const holiday = contract && holidayOn(contract.country, contract.region, date, LANGUAGE);
	if (holiday) cell.createDiv({ cls: "work-hours-holiday", text: holiday });
	if (day?.off) {
		const off = WORDS.off[day.off];
		cell.createDiv({ cls: "work-hours-off", text: day.half ? WORDS.halfOff(off) : off });
	}
}

/** The day's name, which opens it to be changed. */
export function drawDay(row: HTMLElement, plugin: WorkHoursPlugin, date: string) {
	const head = row.createEl("th", { attr: { scope: "row" } });
	const button = head.createEl("button", {
		cls: "work-hours-day",
		text: shortDay(date),
		attr: { "aria-label": WORDS.change(dayName(date)) },
	});
	button.addEventListener("click", () => new DayModal(plugin, date).open());
}

export function drawHead(table: HTMLElement, names: string[]) {
	const row = table.createEl("thead").createEl("tr");
	for (const text of names) row.createEl("th", { text, attr: { scope: "col" } });
}

/** The last row, over the days that are over where a contract measures them, else over all.
 * `moved` is what they did to the balance, which knows nothing before the first day. */
export function drawTotal(table: HTMLElement, plugin: WorkHoursPlugin, dates: string[]) {
	const { contract } = plugin.settings;
	const { days } = plugin.store;
	const { today } = plugin.now();
	const over = contract ? dates.filter((date) => date < today) : dates;
	let done = 0;
	let due = 0;
	let moved = 0;
	for (const date of over) {
		const day = days.get(date);
		done += worked(day);
		if (!contract || date < contract.terms[0]!.from) continue;
		due += owed(contract, date, day);
		moved += worked(day) - owed(contract, date, day);
	}
	const row = table.createEl("tfoot").createEl("tr");
	row.createEl("th", {
		text: over.length < dates.length ? WORDS.untilYesterday : WORDS.total,
		attr: { scope: "row", colspan: 2 },
	});
	row.createEl("td", { text: length(done) });
	return { row, due, moved };
}

export const signed = (minutes: number) => length(minutes, true);

/** Draws `el` again and gives the focus to the twin of the button that had it, where the
 * person has scrolled to. */
export function redraw(el: HTMLElement, draw: () => void) {
	const buttons = () => [...el.querySelectorAll("button")];
	const focused = buttons().findIndex((button) => button === el.doc.activeElement);
	el.empty();
	draw();
	if (focused >= 0) buttons()[focused]?.focus({ preventScroll: true });
}
