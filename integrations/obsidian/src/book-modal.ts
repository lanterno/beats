import { Modal, Notice, Setting } from "obsidian";
import { goToWrong, markField, nameControls } from "./fields.ts";
import type WorkHoursPlugin from "./main.ts";
import { addDays, daysBetween, isDay, isWorkingDay, type Off, OFFS, weekday } from "./model.ts";
import { WORDS } from "./words.ts";

/** Several days off at once. */
export class BookModal extends Modal {
	private readonly plugin: WorkHoursPlugin;
	private first!: HTMLInputElement;
	private last!: HTMLInputElement;
	private said!: HTMLElement;
	private off: Off = "vacation";

	constructor(plugin: WorkHoursPlugin) {
		super(plugin.app);
		this.plugin = plugin;
	}

	onOpen() {
		const { contentEl } = this;
		const { today } = this.plugin.now();
		this.setTitle(WORDS.bookOff);
		nameControls(
			new Setting(contentEl).setName(WORDS.kind).addDropdown((choice) => {
				for (const off of OFFS) choice.addOption(off, WORDS.off[off]);
				choice.setValue(this.off).onChange((value) => (this.off = value as Off));
			}),
			WORDS.kind,
		);
		const date = (name: string, note: string) => {
			let input!: HTMLInputElement;
			const setting = new Setting(contentEl)
				.setName(name)
				.setDesc(note)
				.addText((text) => {
					input = text.setValue(today).inputEl;
					input.type = "date";
					input.value = today;
				});
			nameControls(setting, name);
			return input;
		};
		this.first = date(WORDS.first, "");
		this.last = date(WORDS.last, WORDS.bookNote);
		this.said = contentEl.createDiv({ cls: "work-hours-wrong", attr: { role: "alert" } });
		new Setting(contentEl)
			.addButton((button) => button.setButtonText(WORDS.cancel).onClick(() => this.close()))
			.addButton((button) =>
				button
					.setButtonText(WORDS.save)
					.setCta()
					.onClick(() => this.save()),
			);
	}

	private async save() {
		const { contract } = this.plugin.settings;
		const { store } = this.plugin;
		const [first, last] = [this.first.value, this.last.value];
		markField(this.first, !isDay(first));
		markField(this.last, !isDay(last) || last < first || last > addDays(first, 366));
		if (goToWrong(this.contentEl)) return this.said.setText(WORDS.badRange);
		const dates = daysBetween(first, last).filter(
			(day) => !store.days.has(day) && (contract ? isWorkingDay(contract, day) : weekday(day) < 5),
		);
		if (!dates.length) return this.said.setText(WORDS.nothingToBook);
		this.close();
		let booked = 0;
		for (const date of dates) {
			// The day as the note has it now: something may have been written there since.
			if (!(await store.change(date, (day) => day ?? { spans: [], off: this.off }))) break;
			booked++;
		}
		new Notice(WORDS.booked(booked));
	}
}
