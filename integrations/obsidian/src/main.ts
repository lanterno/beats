import { Notice, Plugin, type WorkspaceLeaf } from "obsidian";
import { DayModal } from "./day-modal.ts";
import {
	type Contract,
	elapsed,
	isForgotten,
	type Now,
	readContract,
	stopped,
	worked,
} from "./model.ts";
import { MonthBlock } from "./month.ts";
import { BLOCK } from "./note.ts";
import { SettingsTab } from "./settings.ts";
import { Store } from "./store.ts";
import { balanceNow, HoursView, VIEW } from "./view.ts";
import { length, WORDS } from "./words.ts";

export interface Settings {
	contract: Contract | null;
	folder: string;
}

const isObject = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null;

export default class WorkHoursPlugin extends Plugin {
	settings: Settings = { contract: null, folder: "Work hours" };
	store!: Store;

	async onload() {
		await this.readSettings();
		this.store = this.addChild(new Store(this.app, () => this.settings.folder));

		this.registerView(VIEW, (leaf) => new HoursView(leaf, this));
		this.registerMarkdownCodeBlockProcessor(BLOCK, (_source, el, context) => {
			context.addChild(new MonthBlock(el, this, context.sourcePath));
		});
		this.addSettingTab(new SettingsTab(this));
		this.addRibbonIcon("clock", WORDS.title, () => this.openView());
		this.addCommand({ id: "open", name: WORDS.open, callback: () => this.openView() });
		this.addCommand({ id: "toggle", name: WORDS.toggle, callback: () => this.toggle() });
		this.addCommand({
			id: "open-note",
			name: WORDS.openNote,
			callback: () => this.openNote(this.now().today.slice(0, 7)),
		});
		this.addStatus();
		this.app.workspace.onLayoutReady(() => this.store.readAll());
	}

	async onExternalSettingsChange() {
		await this.readSettings();
		await this.store.readAll();
	}

	private async readSettings() {
		const kept: unknown = await this.loadData();
		if (!isObject(kept)) return;
		this.settings = {
			contract: readContract(kept.contract),
			folder: typeof kept.folder === "string" ? kept.folder : this.settings.folder,
		};
	}

	async changeSettings(change: Partial<Settings>) {
		const moved = change.folder !== undefined && change.folder !== this.settings.folder;
		this.settings = { ...this.settings, ...change };
		await this.saveData(this.settings);
		if (moved) await this.store.readAll();
		else this.store.again();
	}

	now(): Now {
		const at = new Date();
		const two = (n: number) => String(n).padStart(2, "0");
		return {
			today: `${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}`,
			minute: at.getHours() * 60 + at.getMinutes(),
		};
	}

	async toggle() {
		if (!this.store.ready) return;
		const now = this.now();
		const { running } = this.store;
		if (!running) {
			await this.store.change(now.today, (day = { spans: [] }) =>
				// Another device's start may have come in since the button was drawn.
				day.spans.some(({ to }) => to === null)
					? day
					: { ...day, spans: [...day.spans, { from: now.minute, to: null }] },
			);
		} else if (isForgotten(running, now)) {
			new Notice(WORDS.forgotten);
			new DayModal(this, running.date).open();
		} else {
			await this.store.change(running.date, (day) =>
				day ? stopped(day, running.from, now.minute) : null,
			);
		}
	}

	async openView() {
		const { workspace } = this.app;
		let leaf: WorkspaceLeaf | null | undefined = workspace.getLeavesOfType(VIEW)[0];
		if (!leaf) {
			leaf = workspace.getRightLeaf(false);
			await leaf?.setViewState({ type: VIEW, active: true });
		}
		if (leaf) await workspace.revealLeaf(leaf);
	}

	async openNote(month: string) {
		try {
			await this.app.workspace.getLeaf(false).openFile(await this.store.note(month));
		} catch (error) {
			console.error("Work Hours:", error);
			new Notice(WORDS.failed);
		}
	}

	/** What runs, or the balance, at the foot of the window. Obsidian has none on a phone. */
	private addStatus() {
		const item = this.addStatusBarItem();
		item.addClass("mod-clickable");
		this.registerDomEvent(item, "click", () => void this.openView());
		const draw = () => {
			const now = this.now();
			const { running, days, ready } = this.store;
			const balance = balanceNow(this.settings.contract, days, now);
			const total = worked(days.get(now.today));
			item.setText(
				!ready
					? ""
					: running
						? `● ${length(elapsed(running, now) + (running.date === now.today ? total : 0))}`
						: balance === null
							? length(total)
							: length(balance, true),
			);
			item.setAttribute(
				"aria-label",
				running || balance === null ? WORDS.workedToday : `${WORDS.balance} ${WORDS.asOf}`,
			);
		};
		this.register(this.store.watch(draw));
		let day = this.now().today;
		this.registerInterval(
			window.setInterval(() => {
				const { today } = this.now();
				// A new day moves the balance everywhere it is drawn.
				if (today !== day) this.store.again();
				else draw();
				day = today;
			}, 10_000),
		);
	}
}
