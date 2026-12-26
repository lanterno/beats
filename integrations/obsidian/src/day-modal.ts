import { Modal, Setting } from "obsidian";
import { goToWrong, markField, nameControls } from "./fields.ts";
import type WorkHoursPlugin from "./main.ts";
import { type Day, isForgotten, type Off, OFFS } from "./model.ts";
import { clockText, readClock } from "./note.ts";
import { dayName, WORDS } from "./words.ts";

interface Row {
	el: HTMLElement;
	from: HTMLInputElement;
	to: HTMLInputElement;
}

/** One day, to be changed: its hours, and whether it is a day off. */
export class DayModal extends Modal {
	private readonly plugin: WorkHoursPlugin;
	private readonly date: string;
	/** The day as the note had it when this was opened. */
	private before: Day | undefined;
	private rows: Row[] = [];
	private off: Off | "" = "";
	private half = false;
	private said!: HTMLElement;

	constructor(plugin: WorkHoursPlugin, date: string) {
		super(plugin.app);
		this.plugin = plugin;
		this.date = date;
	}

	onOpen() {
		this.setTitle(dayName(this.date));
		this.draw();
	}

	private draw(said = "") {
		const { contentEl } = this;
		const day = this.plugin.store.days.get(this.date);
		this.before = day;
		this.off = day?.off ?? "";
		this.half = day?.half ?? false;
		this.rows = [];
		contentEl.empty();

		const spans = contentEl.createDiv();
		for (const { from, to } of day?.spans ?? []) {
			this.addRow(spans, clockText(from), to === null ? "" : clockText(to));
		}
		if (!this.rows.length && !this.off) this.addRow(spans);
		const add = new Setting(contentEl).addButton((button) =>
			button.setButtonText(WORDS.addSpan).onClick(() => this.addRow(spans).from.focus()),
		);
		if (this.date === this.plugin.now().today) add.setDesc(WORDS.stillRunning);

		nameControls(
			new Setting(contentEl).setName(WORDS.kind).addDropdown((choice) => {
				choice.addOption("", WORDS.noOff);
				for (const off of OFFS) choice.addOption(off, WORDS.off[off]);
				choice.setValue(this.off).onChange((value) => {
					this.off = value as Off | "";
					half.settingEl.toggle(this.off !== "");
				});
			}),
			WORDS.kind,
		);
		const half = new Setting(contentEl)
			.setName(WORDS.half)
			.addToggle((toggle) => toggle.setValue(this.half).onChange((on) => (this.half = on)));
		nameControls(half, WORDS.half);
		half.settingEl.toggle(this.off !== "");

		this.said = contentEl.createDiv({
			cls: "work-hours-wrong",
			text: said,
			attr: { role: "alert" },
		});
		new Setting(contentEl)
			.addButton((button) => button.setButtonText(WORDS.cancel).onClick(() => this.close()))
			.addButton((button) =>
				button
					.setButtonText(WORDS.save)
					.setCta()
					.onClick(() => this.save()),
			);
	}

	private addRow(spans: HTMLElement, from = "", to = ""): Row {
		const el = spans.createDiv({ cls: "work-hours-span" });
		const time = (label: string, value: string) =>
			el.createEl("label", { text: label }).createEl("input", { type: "time", value });
		const row = { el, from: time(WORDS.spanFrom, from), to: time(WORDS.spanTo, to) };
		el.createEl("button", {
			text: WORDS.remove,
			attr: { "aria-label": WORDS.removeSpan },
		}).addEventListener("click", () => {
			const at = this.rows.indexOf(row);
			this.rows.splice(at, 1);
			el.remove();
			(this.rows[at] ?? this.rows[at - 1])?.from.focus();
		});
		this.rows.push(row);
		return row;
	}

	/** The day as the fields have it, or what is wrong with them, which are then marked. */
	private read(): Day | string {
		let wrong = "";
		const mark = (input: HTMLInputElement, why: string) => {
			markField(input, why !== "");
			wrong ||= why;
		};
		const filled = this.rows.filter(({ from, to }) =>
			[from, to].some(({ value, validity }) => value || validity.badInput),
		);
		const starts = filled.map(({ from }) => readClock(from.value));
		const latest = Math.max(...starts.map((start) => start ?? -1));
		const spans = filled.map(({ from, to }, at) => {
			const start = starts[at] ?? null;
			const end = readClock(to.value);
			mark(from, start === null ? WORDS.noStart : "");
			mark(
				to,
				end === null
					? !to.validity.badInput && start === latest && this.mayRun(start)
						? ""
						: WORDS.noEnd
					: end === start
						? WORDS.sameTime
						: "",
			);
			return { from: start ?? 0, to: end };
		});
		if (!wrong && spans.filter(({ to }) => to === null).length > 1) wrong = WORDS.noEnd;
		if (wrong) return wrong;
		return this.off ? { spans, off: this.off, half: this.half } : { spans };
	}

	/** Whether hours of this day may still have no end: today's, or those of a night shift. */
	private mayRun(from: number): boolean {
		const now = this.plugin.now();
		if (this.date === now.today) return from <= now.minute;
		const ran = this.before?.spans.some((span) => span.to === null && span.from === from);
		return ran === true && !isForgotten({ date: this.date, from }, now);
	}

	private async save() {
		const day = this.read();
		if (typeof day === "string") {
			this.said.setText(day);
			goToWrong(this.contentEl);
			return;
		}
		const { store } = this.plugin;
		let changed = false;
		const kept = await store.change(this.date, (now) => {
			// Another device's hours, or a line written by hand, came in under this window.
			changed = JSON.stringify(now) !== JSON.stringify(this.before);
			return changed ? (now ?? null) : day;
		});
		if (changed) this.draw(WORDS.changedMeanwhile);
		else if (kept) this.close();
	}
}
