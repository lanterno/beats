/**
 * The one writer: answers what the pages ask, in this browser's own storage or
 * in the connected account, and leaves the view for the popup to draw.
 *
 * Everything it touches outside is handed to it, so the tests run it whole
 * with a storage in memory and a scripted server (`keeper.test.ts`).
 */
import type { Answer, Ask, Connection, Stored } from "../messages.ts";
import { accountView } from "./account.ts";
import { type Api, ApiError, createApi, Unreachable } from "./api.ts";
import {
	addProject,
	deleteSession,
	EMPTY,
	endSession,
	type LocalData,
	localView,
	Refusal,
	removeProject,
	renameProject,
	sessionToEnd,
	start,
	startEarlier,
	stop,
} from "./local.ts";
import type { Running, View } from "./types.ts";

export interface World {
	read(): Promise<Stored>;
	write(change: Stored): Promise<void>;
	remove(...keys: (keyof Stored)[]): Promise<void>;
	/** Show the running timer, or none, on the toolbar. */
	paint(running: Running | null): Promise<void>;
	now(): number;
	newId(): string;
	timeZone(): string;
	fetch: typeof fetch;
}

/** An account nothing has been read from yet. */
const UNREAD: Omit<View, "notice"> = {
	mode: "account",
	projects: [],
	offered: [],
	running: null,
	sessions: [],
	last: null,
	asOf: 0,
};

const DISCONNECTED =
	"This browser was disconnected from your account. Time is kept here until you connect again.";

export function createKeeper(world: World) {
	// Changes run one after another, so two never start from the same state.
	let queue: Promise<unknown> = Promise.resolve();
	// How many changes there have been, so that a slow read which began before
	// one is dropped rather than drawn over it.
	let changes = 0;

	function inTurn<T>(work: () => Promise<T>): Promise<T> {
		const turn = queue.then(work);
		queue = turn.catch(() => {});
		return turn;
	}

	async function show(view: View): Promise<void> {
		// It went on, here or on another device.
		if (view.running) await world.remove("paused");
		await world.write({ view });
		await world.paint(view.running);
	}

	async function showLocal(notice: string | null = null): Promise<void> {
		const { local = EMPTY } = await world.read();
		await show({ ...localView(local, world.now()), notice });
	}

	/** What went wrong with the account, in words, after putting it right here. */
	async function troubleWithAccount(error: unknown): Promise<string> {
		if (error instanceof ApiError && error.disconnected) {
			changes++;
			await world.remove("connection", "paused");
			await showLocal(DISCONNECTED);
			return DISCONNECTED;
		}
		if (error instanceof ApiError || error instanceof Unreachable) return error.message;
		console.error(error);
		return "Something went wrong.";
	}

	/** Read the account again. Not in turn: a click must not wait for it. */
	async function refreshAccount(api: Api): Promise<void> {
		const began = changes;
		try {
			const view = await accountView(api, world.now(), world.timeZone());
			if (began === changes) await show({ ...view, notice: null });
		} catch (error) {
			if (began !== changes) return;
			const notice = await troubleWithAccount(error);
			const { view, connection } = await world.read();
			if (connection) await show({ ...(view?.mode === "account" ? view : UNREAD), notice });
		}
	}

	async function refresh(): Promise<void> {
		const { connection, view } = await world.read();
		if (connection) return refreshAccount(createApi(connection.token, world.fetch));
		// The popup refreshes as it opens: what it has to say must outlast that,
		// and goes with the next change.
		await inTurn(() => showLocal(view?.mode === "local" ? view.notice : null));
	}

	/** Only the timer, which another device may have changed. */
	async function poll(): Promise<void> {
		const { connection, view } = await world.read();
		if (!connection) return;
		if (view?.mode !== "account") return refresh();
		const began = changes;
		const api = createApi(connection.token, world.fetch);
		try {
			const { running, project } = await api.timer();
			if (began !== changes) return;
			if (running && project && !view.projects.some((p) => p.id === project.id)) return refresh();
			const moved = running?.start !== view.running?.start;
			await show({ ...view, running, notice: null });
			if (moved) await refreshAccount(api);
		} catch (error) {
			if (began === changes) await troubleWithAccount(error);
		}
	}

	async function changeLocal(change: (data: LocalData) => LocalData): Promise<void> {
		const { local = EMPTY } = await world.read();
		await world.write({ local: change(local) });
	}

	async function askLocal(ask: Ask): Promise<void> {
		const at = world.now();
		await changeLocal((data) => {
			switch (ask.type) {
				case "start":
					return start(data, ask.projectId, at, world.newId());
				case "stop":
					return stop(data, Math.min(ask.at ?? at, at), world.newId());
				case "start-earlier":
					return startEarlier(data, ask.at);
				case "discard":
					return { ...data, running: null };
				case "add-project": {
					const added = addProject(data, ask.name, world.newId());
					return ask.start ? start(added.data, added.id, at, world.newId()) : added.data;
				}
				case "rename-project":
					return renameProject(data, ask.id, ask.name);
				case "remove-project":
					return removeProject(data, ask.id);
				case "delete-session":
					return deleteSession(data, ask.id);
				case "end-session":
					return endSession(data, ask.id, ask.end);
				default:
					return data;
			}
		});
		await showLocal();
	}

	async function askAccount(ask: Ask, api: Api, view: View | undefined): Promise<void> {
		const at = world.now();
		// Shown as soon as the account has it; the figures follow by themselves.
		const running = async (now: Running | null) => {
			if (view) await show({ ...view, running: now, notice: null });
		};
		const startOn = async (projectId: string) => {
			const current = view?.running ?? null;
			if (current?.projectId === projectId) return;
			if (current) {
				await api.stop(current, at);
				await running(null);
			}
			await running(await api.start(projectId, at));
		};
		switch (ask.type) {
			case "start":
				return startOn(ask.projectId);
			case "stop":
				if (!view?.running) return;
				await api.stop(view.running, Math.min(ask.at ?? at, at));
				return running(null);
			case "start-earlier":
				if (!view?.running) return;
				return running(await api.startEarlier(view.running, ask.at, world.timeZone()));
			case "add-project": {
				const { id } = await api.createProject(ask.name.trim());
				return ask.start ? startOn(id) : undefined;
			}
			case "delete-session":
				return api.deleteSession(ask.id);
			case "rename-project":
			case "remove-project":
				throw new Refusal("Change this project in the web app.");
			case "discard":
				if (!view?.running) return;
				await api.discard(view.running, world.timeZone());
				return running(null);
			case "end-session":
				return api.endSession(sessionToEnd(view?.sessions ?? [], ask.id, ask.end), ask.end);
		}
	}

	async function connect(connection: Connection): Promise<void> {
		const { local = EMPTY } = await world.read();
		if (local.running) throw new Refusal("Stop the timer first.");
		changes++;
		await world.write({ connection });
		await world.remove("paused");
		// The old view is the browser's own, and must not pass for the account's.
		await world.remove("view");
		await world.paint(null);
	}

	async function change(ask: Ask): Promise<void> {
		const { connection, view } = await world.read();
		switch (ask.type) {
			case "pause": {
				const running = view?.running;
				if (!running) return;
				await change({ type: "stop" });
				return world.write({ paused: { projectId: running.projectId, at: world.now() } });
			}
			case "connect":
				return connect({ token: ask.token, deviceId: ask.deviceId });
			case "disconnect":
				changes++;
				await world.remove("connection", "paused");
				return showLocal();
			case "carried-project":
				return changeLocal((data) => ({
					...data,
					projects: data.projects.map((p) =>
						p.id === ask.id ? { ...p, carriedTo: ask.accountId } : p,
					),
				}));
			case "carried-session":
				return changeLocal((data) => deleteSession(data, ask.id));
			case "erase":
				await world.write({ local: EMPTY });
				if (!connection) await world.remove("paused");
				return connection ? undefined : showLocal();
		}
		if (!connection) return askLocal(ask);
		changes++;
		const mine = view?.mode === "account" ? view : undefined;
		await askAccount(ask, createApi(connection.token, world.fetch), mine);
	}

	async function answer(ask: Ask): Promise<Answer> {
		if (ask.type === "refresh") {
			await refresh();
			return { ok: true };
		}
		try {
			await inTurn(() => change(ask));
		} catch (error) {
			if (error instanceof Refusal) return { ok: false, error: error.message };
			const said = await inTurn(() => troubleWithAccount(error));
			// What was refused may be why the view is out of date.
			if (error instanceof ApiError && !error.disconnected) void refresh();
			return { ok: false, error: said };
		}
		const { connection } = await world.read();
		if (connection && !ask.type.startsWith("carried")) void refresh();
		return { ok: true };
	}

	/** The keyboard shortcut: stop what runs, or start what ran last. */
	async function toggle(): Promise<Answer> {
		const { view } = await world.read();
		if (view?.running) return answer({ type: "stop" });
		if (view?.last) return answer({ type: "start", projectId: view.last });
		return { ok: false, error: "There is no project to start yet." };
	}

	return { answer, poll, toggle };
}
