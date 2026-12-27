/**
 * Generic offline mutation queue.
 *
 * Persists failed writes in IndexedDB and replays them on reconnect. Every
 * enqueued mutation carries a `clientId` UUID so the server can de-dupe under
 * retries (Stage 1.4). The queue is intentionally ordering-preserving (FIFO)
 * and drain-stops on the first persistent failure — so a write that cannot
 * ever succeed blocks later writes instead of silently dropping them.
 */

const DB_NAME = "beats_offline";
// Never lower: a browser that has opened the database at 2 refuses to open it at 1.
const DB_VERSION = 2;
const STORE_NAME = "mutations";

export type HttpMethod = "POST" | "PUT" | "PATCH" | "DELETE";

export interface PendingMutation {
	id?: number;
	method: HttpMethod;
	path: string;
	body: unknown;
	clientId: string;
	/**
	 * The account (the token's `sub`) the write was made under. The queue is
	 * the browser's, not the account's, so a write replays only under its own
	 * account — never under whoever signs in next on a shared machine. A write
	 * queued before a suspension simply waits, under its own account, for the
	 * next sign-in that is allowed. Absent on rows queued before this field
	 * existed; those replay as they always did.
	 */
	accountId?: string;
	enqueuedAt: string;
	attempts: number;
	lastError?: string;
}

function openDb(): Promise<IDBDatabase> {
	return new Promise((resolve, reject) => {
		const request = indexedDB.open(DB_NAME, DB_VERSION);
		request.onupgradeneeded = () => {
			const db = request.result;
			if (!db.objectStoreNames.contains(STORE_NAME)) {
				db.createObjectStore(STORE_NAME, { keyPath: "id", autoIncrement: true });
			}
		};
		request.onsuccess = () => resolve(request.result);
		request.onerror = () => reject(request.error);
	});
}

export function newClientId(): string {
	if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
		return crypto.randomUUID();
	}
	// Fallback for environments without crypto.randomUUID — unreachable in Chrome 92+
	return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export async function enqueueMutation(
	mutation: Omit<PendingMutation, "id" | "enqueuedAt" | "attempts">,
): Promise<void> {
	const db = await openDb();
	return new Promise((resolve, reject) => {
		const tx = db.transaction(STORE_NAME, "readwrite");
		tx.objectStore(STORE_NAME).add({
			...mutation,
			enqueuedAt: new Date().toISOString(),
			attempts: 0,
		});
		tx.oncomplete = () => resolve();
		tx.onerror = () => reject(tx.error);
	});
}

export async function listPending(): Promise<PendingMutation[]> {
	const db = await openDb();
	return new Promise((resolve, reject) => {
		const tx = db.transaction(STORE_NAME, "readonly");
		const request = tx.objectStore(STORE_NAME).getAll();
		request.onsuccess = () => resolve(request.result as PendingMutation[]);
		request.onerror = () => reject(request.error);
	});
}

/**
 * Whether a queued write is replayed under this account: its own, or one from before rows
 * were stamped. Another account's can wait for ever in a shared browser, so it is neither
 * shown nor waited behind.
 */
export function isOfAccount(mutation: PendingMutation, accountId?: string | null): boolean {
	return mutation.accountId === undefined || mutation.accountId === accountId;
}

/**
 * How many writes of this account are waiting.
 *
 * `apiMutate` asks this before every write, so it is on the hot path, and the
 * queue is nearly always empty: only one that is not is read. Zero when
 * IndexedDB cannot be opened (private mode, SSR, a test with no fake) — the
 * queue cannot hold anything there either, so there is nothing a write could
 * overtake.
 */
export async function countPending(accountId?: string | null): Promise<number> {
	try {
		const db = await openDb();
		const all = await new Promise<number>((resolve, reject) => {
			const tx = db.transaction(STORE_NAME, "readonly");
			const request = tx.objectStore(STORE_NAME).count();
			request.onsuccess = () => resolve(request.result);
			request.onerror = () => reject(request.error);
		});
		if (all === 0) return 0;
		return (await listPending()).filter((m) => isOfAccount(m, accountId)).length;
	} catch {
		return 0;
	}
}

async function removeMutation(id: number): Promise<void> {
	const db = await openDb();
	return new Promise((resolve, reject) => {
		const tx = db.transaction(STORE_NAME, "readwrite");
		tx.objectStore(STORE_NAME).delete(id);
		tx.oncomplete = () => resolve();
		tx.onerror = () => reject(tx.error);
	});
}

async function markAttempt(id: number, error?: string): Promise<void> {
	const db = await openDb();
	return new Promise((resolve, reject) => {
		const tx = db.transaction(STORE_NAME, "readwrite");
		const store = tx.objectStore(STORE_NAME);
		const getReq = store.get(id);
		getReq.onsuccess = () => {
			const row = getReq.result as PendingMutation | undefined;
			if (!row) {
				resolve();
				return;
			}
			row.attempts += 1;
			if (error) row.lastError = error;
			store.put(row);
		};
		tx.oncomplete = () => resolve();
		tx.onerror = () => reject(tx.error);
	});
}

export async function clearAll(): Promise<void> {
	const db = await openDb();
	return new Promise((resolve, reject) => {
		const tx = db.transaction(STORE_NAME, "readwrite");
		tx.objectStore(STORE_NAME).clear();
		tx.oncomplete = () => resolve();
		tx.onerror = () => reject(tx.error);
	});
}

export interface DrainResult {
	drained: number;
	remaining: number;
	error?: string;
}

/**
 * Replay queued mutations in insertion order. Returns when either the queue
 * is empty or a replay throws — the latter keeps the mutation in place so it
 * can be retried on the next reconnect / tick.
 *
 * With `accountId`, a stamped row belonging to another account is left in
 * place and skipped — neither replayed, nor a failure, nor counted drained.
 * It waits, in its own order, for its own account's next sign-in. Unstamped
 * rows predate the stamp and replay under anyone, as they always did.
 */
export async function drainPending(
	replay: (mutation: PendingMutation) => Promise<void>,
	accountId?: string | null,
): Promise<DrainResult> {
	const pending = await listPending();
	let drained = 0;
	let skipped = 0;

	for (const mutation of pending) {
		if (!isOfAccount(mutation, accountId)) {
			skipped += 1;
			continue;
		}
		try {
			await replay(mutation);
			if (mutation.id !== undefined) await removeMutation(mutation.id);
			drained += 1;
		} catch (err) {
			const message = err instanceof Error ? err.message : String(err);
			if (mutation.id !== undefined) await markAttempt(mutation.id, message);
			return { drained, remaining: pending.length - drained, error: message };
		}
	}

	return { drained, remaining: skipped };
}
