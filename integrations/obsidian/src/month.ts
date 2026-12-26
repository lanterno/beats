/** The month's note as it is read: the block of plain lines drawn as a sheet. */
import { MarkdownRenderChild } from "obsidian";
import { holidaysKnown } from "./calendar.ts";
import type WorkHoursPlugin from "./main.ts";
import { addDays, closes, daysOf, owed, worked } from "./model.ts";
import { drawDay, drawHead, drawHours, drawTotal, redraw, signed } from "./table.ts";
import { length, WORDS } from "./words.ts";

export class MonthBlock extends MarkdownRenderChild {
	private readonly plugin: WorkHoursPlugin;
	private readonly path: string;

	constructor(el: HTMLElement, plugin: WorkHoursPlugin, path: string) {
		super(el);
		this.plugin = plugin;
		this.path = path;
	}

	onload() {
		this.register(this.plugin.store.watch(() => this.draw()));
		this.draw();
	}

	private draw() {
		redraw(this.containerEl, () => this.drawSheet());
	}

	private drawSheet() {
		const { containerEl, plugin } = this;
		const { store } = plugin;
		const { contract } = plugin.settings;
		containerEl.addClass("work-hours", "work-hours-month");
		if (!store.ready) return;
		const { today } = plugin.now();
		const month = store.monthOf(this.path);
		if (!month) {
			containerEl.createEl("p", { text: WORDS.elsewhere(store.path(today.slice(0, 7))) });
			return;
		}
		const unread = store.unread.filter((one) => one.month === month);
		if (unread.length) {
			const alert = containerEl.createDiv({ cls: "work-hours-alert" });
			alert.createDiv({ text: WORDS.unread });
			for (const { line, text } of unread) {
				alert.createDiv({ text: WORDS.unreadLine(month, line, text) });
			}
		}

		if (contract?.country && !holidaysKnown(`${month}-01`)) {
			containerEl.createDiv({
				cls: "work-hours-alert",
				text: WORDS.unknownHolidays(month.slice(0, 4)),
			});
		}

		const dates = daysOf(month);
		const yesterday = addDays(today, -1);
		const last = dates[dates.length - 1]!;
		const balances = contract
			? closes(contract, store.days, last < yesterday ? last : yesterday)
			: new Map<string, number>();
		const table = containerEl.createEl("table");
		const owes = contract ? [WORDS.owed, WORDS.balance] : [];
		drawHead(table, [WORDS.day, WORDS.hours, WORDS.worked, ...owes]);
		const body = table.createEl("tbody");
		for (const date of dates) {
			const day = store.days.get(date);
			const row = body.createEl("tr", { cls: date === today ? "is-today" : "" });
			drawDay(row, plugin, date);
			drawHours(row.createEl("td"), plugin, date, day);
			const done = worked(day);
			row.createEl("td", { text: done ? length(done) : "" });
			if (!contract) continue;
			const due = owed(contract, date, day);
			row.createEl("td", { text: due ? length(due) : "" });
			const balance = balances.get(date);
			row.createEl("td", { text: balance === undefined ? "" : signed(balance) });
		}
		const { row, due } = drawTotal(table, plugin, dates);
		if (!contract) return;
		row.createEl("td", { text: length(due) });
		row.createEl("td");
	}
}
