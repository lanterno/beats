/** The months' notes: read when they change, and written one change after another. */
import { type App, Component, normalizePath, Notice, type TAbstractFile, TFile } from "obsidian";
import { type Day, type Running, unended } from "./model.ts";
import { editNote, emptyNote, type Read, readNote, UnreadDay } from "./note.ts";
import { WORDS } from "./words.ts";

type Change = (day: Day | undefined) => Day | null;

export class Store extends Component {
	private readonly app: App;
	private readonly folder: () => string;
	private readonly months = new Map<string, Read>();
	private readonly watching = new Set<() => void>();
	private writing: Promise<unknown> = Promise.resolve();
	private reads = 0;
	/** A note changed while all of them were being read, so what was read may be old. */
	private stale = false;
	private reading = false;
	/** Every day of every note. */
	days = new Map<string, Day>();
	/** Whether the notes were read once: before that, no figure means anything. */
	ready = false;

	constructor(app: App, folder: () => string) {
		super();
		this.app = app;
		this.folder = folder;
	}

	onload() {
		const { vault } = this.app;
		const changed = (file: TAbstractFile) => void this.read(file);
		this.registerEvent(vault.on("modify", changed));
		this.registerEvent(vault.on("create", changed));
		this.registerEvent(vault.on("delete", (file) => this.forget(file.path)));
		this.registerEvent(
			vault.on("rename", (file, from) => {
				this.forget(from);
				// A folder that was renamed took its notes along, without a word on each.
				if (file instanceof TFile) void this.read(file);
				else void this.readAll();
			}),
		);
	}

	path = (month: string) => normalizePath(`${this.folder()}/${month}.md`);

	/** The month a note holds the hours of, or null for any other file. */
	monthOf(path: string): string | null {
		const [month] = /\d{4}-(?:0[1-9]|1[0-2])(?=\.md$)/.exec(path) ?? [];
		return month && path === this.path(month) ? month : null;
	}

	async readAll() {
		const mine = ++this.reads;
		this.reading = true;
		let found: Map<string, Read>;
		do {
			this.stale = false;
			found = await this.readFolder();
			// The folder was changed, or read again, in the meantime.
			if (mine !== this.reads) return;
		} while (this.stale);
		this.reading = false;
		this.months.clear();
		for (const [month, read] of found) this.months.set(month, read);
		this.ready = true;
		this.tell();
	}

	private async readFolder() {
		const { vault } = this.app;
		const folder = normalizePath(this.folder());
		const files =
			folder === "/" ? vault.getRoot().children : vault.getFolderByPath(folder)?.children;
		const found = new Map<string, Read>();
		for (const file of [...(files ?? [])]) {
			const month = this.monthOf(file.path);
			if (month && file instanceof TFile) {
				found.set(month, readNote(await vault.cachedRead(file), month));
			}
		}
		return found;
	}

	private async read(file: TAbstractFile) {
		const month = this.monthOf(file.path);
		// Before the first reading, Obsidian says "create" of every file there is.
		if (!month || !(file instanceof TFile)) return;
		if (this.reading) this.stale = true;
		if (!this.ready) return;
		this.keep(month, await this.app.vault.cachedRead(file));
	}

	private keep(month: string, note: string) {
		if (this.reading) this.stale = true;
		this.months.set(month, readNote(note, month));
		this.tell();
	}

	private forget(path: string) {
		const month = this.monthOf(path);
		if (month && this.reading) this.stale = true;
		if (month && this.months.delete(month)) this.tell();
	}

	private tell() {
		this.days = new Map([...this.months.values()].flatMap(({ days }) => [...days]));
		for (const watcher of this.watching) watcher();
	}

	/** Calls back after every change, until the returned function is called. */
	watch(watcher: () => void): () => void {
		this.watching.add(watcher);
		return () => this.watching.delete(watcher);
	}

	/** After a change of the settings, which every figure follows from. */
	again = () => this.tell();

	get running(): Running | null {
		return unended(this.days)[0] ?? null;
	}

	/** The lines no figure counts, by month. */
	get unread() {
		return [...this.months]
			.sort(([a], [b]) => (a < b ? -1 : 1))
			.flatMap(([month, { unread }]) => unread.map((line) => ({ month, ...line })));
	}

	/** The month's note, made if there is none. */
	async note(month: string): Promise<TFile> {
		const { vault } = this.app;
		const path = this.path(month);
		const there = vault.getFileByPath(path);
		if (there) return there;
		const folder = path.slice(0, Math.max(0, path.lastIndexOf("/")));
		if (folder && !vault.getFolderByPath(folder)) await vault.createFolder(folder);
		return vault.create(path, emptyNote());
	}

	/** Changes one day in its note as it stands there now, and says whether it did. */
	change(date: string, change: Change): Promise<boolean> {
		const run = async () => {
			try {
				const file = await this.note(date.slice(0, 7));
				const note = await this.app.vault.process(file, (text) => editNote(text, date, change));
				this.keep(date.slice(0, 7), note);
				return true;
			} catch (error) {
				if (error instanceof UnreadDay) new Notice(WORDS.unreadDay(error.line.line));
				else {
					console.error("Work Hours:", error);
					new Notice(WORDS.failed);
				}
				return false;
			}
		};
		const done = this.writing.then(run);
		this.writing = done;
		return done;
	}
}
