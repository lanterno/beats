import { ItemView, type WorkspaceLeaf } from "obsidian";
import { BookModal } from "./book-modal.ts";
import { holidayOn, holidaysKnown } from "./calendar.ts";
import { DayModal } from "./day-modal.ts";
import type WorkHoursPlugin from "./main.ts";
import {
	addDays,
	closes,
	type Contract,
	type Days,
	daysBetween,
	elapsed,
	empty,
	mondayOf,
	nextHoliday,
	type Now,
	owed,
	unended,
	vacationIn,
	worked,
} from "./model.ts";
import { clockText } from "./note.ts";
import { ContractModal } from "./settings.ts";
import { drawDay, drawHead, drawHours, drawTotal, redraw, signed } from "./table.ts";
import { dayName, fullDate, LANGUAGE, length, number, shortDay, WORDS } from "./words.ts";

export const VIEW = "work-hours";

/** The balance at the end of yesterday, or null before anything counts. */
export function balanceNow(contract: Contract | null, days: Days, { today }: Now): number | null {
	const yesterday = addDays(today, -1);
	return (contract && closes(contract, days, yesterday).get(yesterday)) ?? null;
}

export class HoursView extends ItemView {
	private readonly plugin: WorkHoursPlugin;
	/** The Monday shown, or null for the week that is today's. */
	private monday: string | null = null;
	private drawn: Now | null = null;

	constructor(leaf: WorkspaceLeaf, plugin: WorkHoursPlugin) {
		super(leaf);
		this.plugin = plugin;
		this.icon = "clock";
	}

	// Methods, since Obsidian asks for the type before a field of this class is there.
	getViewType() {
		return VIEW;
	}

	getDisplayText() {
		return WORDS.title;
	}

	async onOpen() {
		this.contentEl.addClass("work-hours");
		this.register(this.plugin.store.watch(() => this.draw()));
		this.registerInterval(
			window.setInterval(() => {
				const now = this.plugin.now();
				const moved = now.today !== this.drawn?.today;
				if (moved || (this.plugin.store.running && now.minute !== this.drawn?.minute)) this.draw();
			}, 5_000),
		);
		this.draw();
	}

	private draw() {
		const now = this.plugin.now();
		this.drawn = now;
		redraw(this.contentEl, () => {
			if (!this.plugin.store.ready) return;
			this.drawClock(now);
			this.drawBalance(now);
			this.drawWeek(now);
			this.drawFoot(now);
		});
	}

	private drawClock(now: Now) {
		const { plugin } = this;
		const { running, days } = plugin.store;
		const { contract } = plugin.settings;
		const today = days.get(now.today);
		const live = running?.date === now.today ? Math.max(0, elapsed(running, now)) : 0;
		const due = contract ? owed(contract, now.today, today) : 0;
		const done = length(worked(today) + live);
		const section = this.contentEl.createDiv({ cls: "work-hours-clock" });
		const text = section.createDiv();
		text.createDiv({ cls: "work-hours-label", text: WORDS.today });
		text.createDiv({
			cls: "work-hours-figure",
			text: due ? WORDS.ofOwed(done, length(due)) : done,
		});
		if (running) {
			const at = clockText(running.from);
			const day = running.date === now.today ? "" : `${shortDay(running.date)}, `;
			text.createDiv({ cls: "work-hours-soft", text: WORDS.runningSince(day + at) });
		}
		section
			.createEl("button", {
				cls: running ? "mod-warning" : "mod-cta",
				text: running ? WORDS.stop : WORDS.start,
			})
			.addEventListener("click", () => void plugin.toggle());
	}

	private drawBalance(now: Now) {
		const { plugin, contentEl } = this;
		const { contract } = plugin.settings;
		const { days, unread } = plugin.store;
		const section = contentEl.createDiv({ cls: "work-hours-balance" });
		if (!contract) {
			section.createEl("p", { text: WORDS.setUpAsk });
			section
				.createEl("button", { text: WORDS.setUp })
				.addEventListener("click", () => new ContractModal(plugin).open());
		} else {
			const balance = balanceNow(contract, days, now);
			section.createDiv({ cls: "work-hours-label", text: WORDS.balance });
			section.createDiv({
				cls: "work-hours-figure",
				text: length(balance ?? contract.opening, true),
			});
			section.createDiv({
				cls: "work-hours-soft",
				text: balance === null ? WORDS.from(fullDate(contract.terms[0]!.from)) : WORDS.asOf,
			});
			if (contract.country && !holidaysKnown(now.today)) {
				section.createEl("p", {
					cls: "work-hours-alert",
					text: WORDS.unknownHolidays(now.today.slice(0, 4)),
				});
			}
			// This week and the last: one that stays empty on purpose is asked about no longer.
			const dates = daysBetween(addDays(mondayOf(now.today), -7), now.today);
			const missing = empty(contract, days, dates, now.today);
			if (missing.length) {
				const ask = section.createDiv({ cls: "work-hours-empty" });
				ask.createDiv({ text: WORDS.emptyDays(missing.length) });
				for (const date of missing) {
					ask
						.createEl("button", {
							text: shortDay(date),
							attr: { "aria-label": WORDS.change(dayName(date)) },
						})
						.addEventListener("click", () => new DayModal(plugin, date).open());
				}
			}
		}
		const forgotten = unended(days).slice(1);
		if (forgotten.length) {
			const alert = section.createDiv({ cls: "work-hours-alert" });
			alert.createDiv({ text: WORDS.unended });
			for (const { date, from } of forgotten) {
				alert
					.createEl("button", {
						text: `${shortDay(date)}, ${clockText(from)}–`,
						attr: { "aria-label": WORDS.change(dayName(date)) },
					})
					.addEventListener("click", () => new DayModal(plugin, date).open());
			}
		}
		if (unread.length) {
			const alert = section.createDiv({ cls: "work-hours-alert" });
			alert.createDiv({ text: WORDS.unread });
			for (const { month, line, text } of unread) {
				alert
					.createEl("button", { text: WORDS.unreadLine(month, line, text) })
					.addEventListener("click", () => void plugin.openNote(month));
			}
		}
	}

	private drawWeek(now: Now) {
		const { plugin, contentEl } = this;
		const { contract } = plugin.settings;
		const { days } = plugin.store;
		const current = mondayOf(now.today);
		const monday = this.monday ?? current;
		const dates = daysBetween(monday, addDays(monday, 6));
		const section = contentEl.createDiv({ cls: "work-hours-week" });
		const head = section.createDiv({ cls: "work-hours-head" });
		const step = (text: string, label: string, by: number) =>
			head
				.createEl("button", { cls: "clickable-icon", text, attr: { "aria-label": label } })
				.addEventListener("click", () => {
					const next = addDays(monday, by);
					this.monday = next === current ? null : next;
					this.draw();
				});
		step("‹", WORDS.previousWeek, -7);
		head.createDiv({
			cls: "work-hours-label",
			text: monday === current ? WORDS.thisWeek : WORDS.weekOf(fullDate(monday)),
		});
		step("›", WORDS.nextWeek, 7);

		const table = section.createEl("table");
		drawHead(table, [WORDS.day, WORDS.hours, WORDS.worked, WORDS.difference]);
		const body = table.createEl("tbody");
		for (const date of dates) {
			const day = days.get(date);
			const row = body.createEl("tr", { cls: date === now.today ? "is-today" : "" });
			drawDay(row, plugin, date);
			drawHours(row.createEl("td"), plugin, date, day);
			const done = worked(day);
			row.createEl("td", { text: done ? length(done) : "" });
			const over = contract && date < now.today && date >= contract.terms[0]!.from;
			const moved = over ? done - owed(contract, date, day) : 0;
			row.createEl("td", { text: moved ? signed(moved) : "" });
		}
		const { row, moved } = drawTotal(table, plugin, dates);
		row.createEl("td", { text: contract ? signed(moved) : "" });
	}

	private drawFoot(now: Now) {
		const { plugin, contentEl } = this;
		const { contract } = plugin.settings;
		const section = contentEl.createDiv({ cls: "work-hours-foot" });
		if (contract?.vacation != null) {
			const year = (this.monday ?? now.today).slice(0, 4);
			const { taken, ahead } = vacationIn(contract, plugin.store.days, year, now.today);
			const said = WORDS.vacation(year, number(taken), number(contract.vacation));
			section.createDiv({
				text: ahead ? `${said}, ${WORDS.vacationAhead(number(ahead))}` : said,
			});
		}
		const next = contract && nextHoliday(contract, now.today);
		if (next) {
			const name = holidayOn(contract.country, contract.region, next, LANGUAGE)!;
			section.createDiv({ text: WORDS.nextHoliday(name, dayName(next)) });
		}
		const buttons = section.createDiv({ cls: "work-hours-buttons" });
		buttons
			.createEl("button", { text: WORDS.bookOff })
			.addEventListener("click", () => new BookModal(plugin).open());
		buttons.createEl("button", { text: WORDS.openNote }).addEventListener("click", () => {
			void plugin.openNote((this.monday ?? now.today).slice(0, 7));
		});
	}
}
