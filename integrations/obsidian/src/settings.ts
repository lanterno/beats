import { Modal, PluginSettingTab, Setting } from "obsidian";
import { COUNTRY_CODES, FIRST_DAY, regionsOf } from "./calendar.ts";
import { addField, goToWrong, nameControls } from "./fields.ts";
import type WorkHoursPlugin from "./main.ts";
import {
	addDays,
	type Contract,
	daysBetween,
	inOrder,
	isHours,
	isPercent,
	isStart,
	isVacation,
	mondayOf,
	type Term,
} from "./model.ts";
import { fullDate, WORDS } from "./words.ts";

/** What somebody who has said nothing yet most likely has. */
function likely(today: string): Contract {
	const [, country = ""] = /-([A-Z]{2})\b/.exec(navigator.language) ?? [];
	return {
		terms: [{ from: today, hours: 40, percent: 100 }],
		opening: 0,
		country: COUNTRY_CODES.includes(country) ? country : "",
		region: "",
		weekdays: [0, 1, 2, 3, 4],
		vacation: null,
	};
}

/** The fields of a contract. Each is kept once it is left, but for one that makes no
 * sense, which says so and leaves what was there before. */
function drawContract(el: HTMLElement, plugin: WorkHoursPlugin) {
	const contract = plugin.settings.contract ?? likely(plugin.now().today);
	const keep = (change: Partial<Contract>) => {
		Object.assign(contract, change);
		void plugin.changeSettings({ contract });
	};
	const numberIf = (is: (n: unknown) => n is number) => (text: string) =>
		text !== "" && is(Number(text)) ? Number(text) : undefined;

	el.addClass("work-hours-settings");
	const terms = el.createDiv();
	const drawTerm = (term: Term) => {
		const first = term === contract.terms[0];
		const change = (to: Partial<Term>) => {
			Object.assign(term, to);
			keep({ terms: inOrder(contract.terms) });
		};
		const name = first ? WORDS.contractFrom : WORDS.contractChange;
		const from = new Setting(terms).setName(name);
		if (first) from.setDesc(WORDS.contractFromNote);
		addField(from, {
			type: "date",
			label: name,
			value: term.from,
			min: FIRST_DAY,
			// Two on one day would leave one of them without a day.
			read: (day) =>
				isStart(day) && !contract.terms.some((one) => one !== term && one.from === day)
					? day
					: undefined,
			wrong: WORDS.badStart(fullDate(FIRST_DAY)),
			take: (day) => {
				change({ from: day });
				drawTerms();
			},
		});
		if (first) drawOpening(terms);
		else {
			from.addButton((button) =>
				button.setButtonText(WORDS.remove).onClick(() => {
					keep({ terms: contract.terms.filter((one) => one !== term) });
					drawTerms();
				}),
			);
		}
		addField(new Setting(terms).setName(WORDS.fullWeek), {
			type: "number",
			label: WORDS.fullWeek,
			value: String(term.hours),
			read: numberIf(isHours),
			wrong: WORDS.badNumber(1, 80),
			take: (hours) => change({ hours }),
		});
		const percent = new Setting(terms).setName(WORDS.percent);
		if (first) percent.setDesc(WORDS.percentNote);
		addField(percent, {
			type: "number",
			label: WORDS.percent,
			value: String(term.percent),
			read: numberIf(isPercent),
			wrong: WORDS.badNumber(1, 100),
			take: (n) => change({ percent: n }),
		});
	};

	const drawOpening = (parent: HTMLElement) => {
		let behind = contract.opening < 0;
		let hours = Math.floor(Math.abs(contract.opening) / 60);
		let minutes = Math.round(Math.abs(contract.opening) % 60);
		const take = () => keep({ opening: (hours * 60 + minutes) * (behind ? -1 : 1) });
		const whole = (most: number) =>
			numberIf((n): n is number => Number.isInteger(n) && Number(n) >= 0 && Number(n) <= most);
		const opening = new Setting(parent)
			.setName(WORDS.opening)
			.setDesc(WORDS.openingNote)
			.addDropdown((sign) =>
				sign
					.addOption("ahead", WORDS.ahead)
					.addOption("behind", WORDS.behind)
					.setValue(behind ? "behind" : "ahead")
					.onChange((value) => {
						behind = value === "behind";
						take();
					}),
			);
		addField(opening, {
			type: "number",
			label: `${WORDS.opening}, ${WORDS.openingHours}`,
			value: String(hours),
			read: whole(9999),
			wrong: WORDS.badNumber(0, 9999),
			take: (n) => {
				hours = n;
				take();
			},
		});
		opening.controlEl.appendText("h");
		addField(opening, {
			type: "number",
			label: `${WORDS.opening}, ${WORDS.openingMinutes}`,
			value: String(minutes),
			read: whole(59),
			wrong: WORDS.badNumber(0, 59),
			take: (n) => {
				minutes = n;
				take();
			},
		});
		opening.controlEl.appendText("min");
		nameControls(opening, WORDS.opening);
	};

	const drawTerms = () => {
		terms.empty();
		for (const term of contract.terms) drawTerm(term);
	};
	drawTerms();

	new Setting(el)
		.setName(WORDS.addChange)
		.setDesc(WORDS.addChangeNote)
		.addButton((button) =>
			button.setButtonText(WORDS.add).onClick(() => {
				const last = contract.terms[contract.terms.length - 1]!;
				const { today } = plugin.now();
				const from = today > last.from ? today : addDays(last.from, 1);
				keep({ terms: [...contract.terms, { ...last, from }] });
				drawTerms();
				const dates = terms.querySelectorAll<HTMLInputElement>('input[type="date"]');
				dates[dates.length - 1]?.focus();
			}),
		);

	const names = new Intl.DisplayNames(WORDS.locale, { type: "region" });
	const countries = COUNTRY_CODES.map((code) => ({ code, name: names.of(code) ?? code })).sort(
		(a, b) => a.name.localeCompare(b.name, WORDS.locale),
	);
	const country = new Setting(el)
		.setName(WORDS.country)
		.setDesc(WORDS.countryNote)
		.addDropdown((choice) => {
			choice.addOption("", WORDS.noCountry);
			for (const { code, name } of countries) choice.addOption(code, name);
			choice.setValue(contract.country).onChange((code) => {
				keep({ country: code, region: "" });
				drawRegion();
			});
		});
	nameControls(country, WORDS.country);
	const region = el.createDiv();
	const drawRegion = () => {
		region.empty();
		const regions = regionsOf(contract.country);
		if (!regions.length) return;
		const setting = new Setting(region).setName(WORDS.region).addDropdown((choice) => {
			choice.addOption("", WORDS.wholeCountry);
			for (const { code, name } of regions) choice.addOption(code, name);
			choice.setValue(contract.region).onChange((code) => keep({ region: code }));
		});
		nameControls(setting, WORDS.region);
	};
	drawRegion();

	const usual = new Setting(el).setName(WORDS.weekdays).setDesc(WORDS.weekdaysNote);
	usual.controlEl.setAttrs({ role: "group", "aria-label": WORDS.weekdays });
	const letters = new Intl.DateTimeFormat(WORDS.locale, { weekday: "short", timeZone: "UTC" });
	const monday = mondayOf(plugin.now().today);
	for (const [at, date] of daysBetween(monday, addDays(monday, 4)).entries()) {
		const label = usual.controlEl.createEl("label", { cls: "work-hours-weekday" });
		const box = label.createEl("input", { type: "checkbox" });
		box.checked = contract.weekdays.includes(at);
		label.appendText(letters.format(new Date(date)));
		box.addEventListener("change", () => {
			const others = contract.weekdays.filter((one) => one !== at);
			keep({ weekdays: box.checked ? [...others, at].sort() : others });
		});
	}

	addField<number | null>(
		new Setting(el).setName(WORDS.vacationDays).setDesc(WORDS.vacationDaysNote),
		{
			type: "number",
			label: WORDS.vacationDays,
			value: contract.vacation === null ? "" : String(contract.vacation),
			read: (text) => (text === "" ? null : numberIf(isVacation)(text)),
			wrong: WORDS.badNumber(0, 366),
			take: (vacation) => keep({ vacation }),
		},
	);
}

/** The same fields, from the sidebar's first question. */
export class ContractModal extends Modal {
	private readonly plugin: WorkHoursPlugin;

	constructor(plugin: WorkHoursPlugin) {
		super(plugin.app);
		this.plugin = plugin;
	}

	onOpen() {
		this.setTitle(WORDS.setUp);
		drawContract(this.contentEl.createDiv(), this.plugin);
		new Setting(this.contentEl).addButton((button) =>
			button
				.setButtonText(WORDS.done)
				.setCta()
				.onClick(async () => {
					if (goToWrong(this.contentEl)) return;
					// Somebody may find every field right as it was proposed.
					const contract = this.plugin.settings.contract ?? likely(this.plugin.now().today);
					await this.plugin.changeSettings({ contract });
					this.close();
				}),
		);
	}
}

export class SettingsTab extends PluginSettingTab {
	private readonly plugin: WorkHoursPlugin;

	constructor(plugin: WorkHoursPlugin) {
		super(plugin.app, plugin);
		this.plugin = plugin;
	}

	display() {
		const { containerEl, plugin } = this;
		containerEl.empty();
		drawContract(containerEl.createDiv(), plugin);
		new Setting(containerEl)
			.setName(WORDS.folder)
			.setDesc(WORDS.folderNote)
			.addText((text) => {
				text.inputEl.setAttribute("aria-label", WORDS.folder);
				text.setValue(plugin.settings.folder);
				// As the field is left: each letter on the way would be a folder of its own.
				text.inputEl.addEventListener("change", () => {
					void plugin.changeSettings({ folder: text.getValue().trim() });
				});
			});
		new Setting(containerEl)
			.setName(WORDS.about)
			.setDesc(WORDS.aboutNote)
			.addButton((button) =>
				button.setButtonText(WORDS.aboutOpen).onClick(() => {
					window.open("https://lifepete.com");
				}),
			);
	}
}
