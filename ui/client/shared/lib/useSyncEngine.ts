/**
 * Sync engine — drains the offline mutation queue on reconnect and on a slow
 * interval (belt + braces for tabs that miss the `online` event). Exposes the
 * pending count and a syncing flag for header status UI.
 *
 * The engine is a singleton by design: instantiate it once at the app root
 * (Layout) via `useSyncEngine()`, then read its observable state anywhere via
 * `useSyncStatus()`. Multiple drains cannot overlap — the engine holds a local
 * mutex.
 */

import { useEffect, useState } from "react";
import { ApiError, replayMutation } from "@/shared/api";
import { sessionAccountId } from "@/shared/session";
import { drainPending, isOfAccount, listPending, type PendingMutation } from "./mutationQueue";
import { subscribeSuspension, suspensionNotice } from "./suspension";

const IDLE_POLL_MS = 30_000;
const ACTIVE_POLL_MS = 5_000;

type Listener = (snapshot: SyncSnapshot) => void;

/** What a drain did, for whoever shows what the replayed writes changed. */
export interface Replayed {
	/** The last start, switch or stop the API refused for good, such as a stop after another
	 *  device had changed the timer. */
	refused: ApiError | null;
}

/** A timer write that the signed-in account's drain would send. */
function isOwnTimerWrite(mutation: PendingMutation): boolean {
	return (
		/^\/api\/projects\/(.+\/)?(start|switch|stop)$/.test(mutation.path) &&
		isOfAccount(mutation, sessionAccountId())
	);
}

export interface SyncSnapshot {
	/** The signed-in account's own: another's is not theirs to wonder about. */
	pendingCount: number;
	syncing: boolean;
	online: boolean;
	lastError?: string;
}

class SyncController {
	private listeners = new Set<Listener>();
	private replayedListeners = new Set<(replayed: Replayed) => void>();
	/** Not another account's: those can wait for ever in a shared browser. */
	timerWriteWaits = false;
	private snapshot: SyncSnapshot = {
		pendingCount: 0,
		syncing: false,
		online: typeof navigator === "undefined" ? true : navigator.onLine,
	};
	private draining = false;
	private started = false;
	private stopFns: Array<() => void> = [];

	subscribe(listener: Listener): () => void {
		this.listeners.add(listener);
		listener(this.snapshot);
		return () => {
			this.listeners.delete(listener);
		};
	}

	onReplayed(listener: (replayed: Replayed) => void): () => void {
		this.replayedListeners.add(listener);
		return () => {
			this.replayedListeners.delete(listener);
		};
	}

	getSnapshot(): SyncSnapshot {
		return this.snapshot;
	}

	private emit(partial: Partial<SyncSnapshot>) {
		this.snapshot = { ...this.snapshot, ...partial };
		for (const l of this.listeners) l(this.snapshot);
	}

	async refreshPending(): Promise<void> {
		try {
			const account = sessionAccountId();
			const pending = (await listPending()).filter((m) => isOfAccount(m, account));
			this.timerWriteWaits = pending.some(isOwnTimerWrite);
			this.emit({ pendingCount: pending.length });
		} catch {
			// IndexedDB unavailable (private mode, SSR, tests) — leave count as-is.
		}
	}

	async drain(): Promise<void> {
		if (this.draining) return;
		// A suspended account replays nothing: its writes wait, stamped, for
		// a sign-in that is allowed. 403s are retryable, so nothing would be
		// dropped anyway — this just stops the futile traffic.
		if (suspensionNotice() !== null) return;
		this.draining = true;
		this.emit({ syncing: true });
		try {
			// Only the signed-in account's writes (and unstamped rows from
			// before the stamp existed); another account's wait in place.
			const waited = this.timerWriteWaits;
			let refused: ApiError | null = null;
			const result = await drainPending(
				(mutation) =>
					replayPoisonAware(mutation, (refusal) => {
						if (isOwnTimerWrite(mutation)) refused = refusal;
					}),
				sessionAccountId(),
			);
			await this.refreshPending();
			this.emit({ syncing: false, lastError: result.error });
			// Nothing replayed here, yet nothing left: another tab sent it.
			if (result.drained > 0 || (waited && !this.timerWriteWaits)) {
				for (const l of this.replayedListeners) l({ refused });
			}
		} finally {
			this.draining = false;
		}
	}

	start(): void {
		if (this.started) {
			// The app is back after somebody signed in, without a page load: what waited for
			// their account is sent now, not at the next look.
			notifySyncWork();
			return;
		}
		this.started = true;

		// A suspension stops the polling outright, until the page reloads:
		// the full-page notice is up, and a timer asking the API every few
		// seconds for another 403 serves nobody.
		this.stopFns.push(
			subscribeSuspension(() => {
				if (suspensionNotice() !== null) this.stop();
			}),
		);

		const onOnline = () => {
			this.emit({ online: true });
			void this.drain();
		};
		const onOffline = () => this.emit({ online: false });

		if (typeof window !== "undefined") {
			window.addEventListener("online", onOnline);
			window.addEventListener("offline", onOffline);
			this.stopFns.push(() => window.removeEventListener("online", onOnline));
			this.stopFns.push(() => window.removeEventListener("offline", onOffline));
		}

		// Poll: fast when there is work to do, slow when idle.
		let timer: ReturnType<typeof setTimeout> | undefined;
		const schedule = () => {
			const delay = this.snapshot.pendingCount > 0 ? ACTIVE_POLL_MS : IDLE_POLL_MS;
			timer = setTimeout(async () => {
				if (this.snapshot.online && this.snapshot.pendingCount > 0) {
					await this.drain();
				} else {
					await this.refreshPending();
				}
				schedule();
			}, delay);
		};
		schedule();
		this.stopFns.push(() => {
			if (timer) clearTimeout(timer);
		});

		void this.refreshPending().then(() => {
			if (this.snapshot.online && this.snapshot.pendingCount > 0) void this.drain();
		});
	}

	stop(): void {
		for (const fn of this.stopFns) fn();
		this.stopFns = [];
		this.started = false;
	}
}

const controller = new SyncController();

/**
 * The 4xx answers that mean "ask again", not "never again".
 *
 * Everything else in the 4xx range is the server saying this write will
 * never be applied, however many times it is sent. These four are not:
 *
 * - **401, 403** — the session expired or was refused while the write
 *   waited. The write is still wanted; what needs mending is the sign-in.
 * - **408, 429** — the server's own pace: too slow, or too fast.
 *
 * And one by code rather than status: a 409 `IDEMPOTENT_IN_PROGRESS` is the
 * idempotency middleware saying the first copy of this very write is still
 * being handled (api/src/beats/api/middleware/idempotency.py). Dropping it
 * threw away the one answer that means "the write is landing, ask again in a
 * moment" — and with it, silently, the write (#376). The companion's queue
 * has made the same distinction since #372 (docs/companion-offline.md,
 * rule 7).
 */
const RETRYABLE_STATUSES = new Set([401, 403, 408, 429]);

function isRetryable(err: ApiError): boolean {
	if (RETRYABLE_STATUSES.has(err.statusCode)) return true;
	return err.statusCode === 409 && err.code === "IDEMPOTENT_IN_PROGRESS";
}

/**
 * Replay a queued mutation with "poison-aware" handling: if the
 * server returns a 4xx that will never succeed, the mutation is
 * permanently dropped from the queue (resolves successfully so
 * drainPending removes it). Network errors, 5xx and the retryable
 * 4xx above still bubble up so the queue keeps the mutation for
 * the next reconnect.
 *
 * Without this, a single poisoned mutation (validation against a
 * since-changed schema, a 404 for a deleted project, an
 * unprocessable body from an old client version) would block
 * every subsequent drain forever — drainPending stops on the
 * first error, attempts increment indefinitely, and mutations
 * after the bad one never get tried.
 *
 * `onDropped` is given the refusal of a dropped one.
 *
 * Exported for testing.
 */
export async function replayPoisonAware(
	mutation: PendingMutation,
	onDropped?: (refusal: ApiError) => void,
): Promise<void> {
	try {
		await replayMutation(mutation);
	} catch (err) {
		if (err instanceof ApiError && err.statusCode >= 400 && err.statusCode < 500) {
			if (isRetryable(err)) throw err;
			// Server-confirmed permanent failure — log and drop. The
			// alternative (keep retrying) would never succeed and
			// would block the rest of the queue.
			console.warn(
				`[sync] dropping poisoned mutation ${mutation.method} ${mutation.path}: ${err.message}`,
			);
			onDropped?.(err);
			return;
		}
		throw err;
	}
}

/** Notify the engine that new work was enqueued — triggers an opportunistic drain. */
export function notifySyncWork(): void {
	void controller.refreshPending().then(() => {
		if (controller.getSnapshot().online) void controller.drain();
	});
}

/** Tells the listener once a drain has sent queued writes; returns how to stop. */
export function onReplayed(listener: (replayed: Replayed) => void): () => void {
	return controller.onReplayed(listener);
}

/**
 * Whether a start, switch or stop of this account is still queued. The server
 * knows nothing of it, so its timer status is older than what the page shows.
 */
export function timerWriteWaits(): boolean {
	return controller.timerWriteWaits;
}

/**
 * Install the engine at the app root. Call this **exactly once**, inside
 * `Layout.tsx`. It starts the singleton controller (online/offline listeners,
 * poll loop, initial drain) and returns a live snapshot.
 *
 * Any other component that just needs to display sync state must call
 * {@link useSyncStatus} instead — invoking `useSyncEngine` multiple times is
 * a no-op (the controller's `start()` is idempotent) but carries the wrong
 * intent and will confuse future readers.
 */
export function useSyncEngine(): SyncSnapshot {
	const [snapshot, setSnapshot] = useState<SyncSnapshot>(() => controller.getSnapshot());

	useEffect(() => {
		controller.start();
		const unsubscribe = controller.subscribe(setSnapshot);
		return () => {
			unsubscribe();
		};
	}, []);

	return snapshot;
}

/**
 * Subscribe to sync state. Safe to call from any component; does NOT start
 * the engine — that happens once in `Layout.tsx` via {@link useSyncEngine}.
 * Use this hook for header badges, settings panels, or any read-only UI.
 */
export function useSyncStatus(): SyncSnapshot {
	const [snapshot, setSnapshot] = useState<SyncSnapshot>(() => controller.getSnapshot());
	useEffect(() => controller.subscribe(setSnapshot), []);
	return snapshot;
}
