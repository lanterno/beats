/**
 * Tests for replayPoisonAware — the wrapper that lets the sync
 * engine drop client-side-permanent failures (4xx) instead of
 * retrying them forever and blocking the rest of the queue.
 *
 * The realistic shape of the bug this guards: a user goes
 * offline, edits something with an invalid value (or a
 * since-deleted project_id), reconnects. The first replay
 * 422s. Without poison-aware handling, the queue's drain stops
 * there — every later mutation in the queue is stuck. With
 * poison-aware handling, the bad mutation is dropped (logged)
 * and drain continues.
 */
import "fake-indexeddb/auto";
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/shared/api";
import { provideSession } from "@/shared/session";
import { clearAll, enqueueMutation, listPending } from "./mutationQueue";
import {
	notifySyncWork,
	onReplayed,
	replayPoisonAware,
	timerWriteWaits,
	useSyncEngine,
	useSyncStatus,
} from "./useSyncEngine";

const mutation = {
	id: 1,
	method: "POST" as const,
	path: "/api/projects",
	body: { name: "" },
	clientId: "abc123",
	enqueuedAt: "2026-04-30T10:00:00Z",
	attempts: 0,
};

const consoleWarnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
afterEach(() => consoleWarnSpy.mockClear());

describe("replayPoisonAware", () => {
	let originalFetch: typeof globalThis.fetch;
	beforeEach(() => {
		originalFetch = globalThis.fetch;
	});
	afterEach(() => {
		globalThis.fetch = originalFetch;
	});

	function mockFetch(status: number, body: unknown = {}) {
		const response = {
			ok: status < 400,
			status,
			statusText: "",
			json: () => Promise.resolve(body),
		} as Response;
		globalThis.fetch = vi.fn(() => Promise.resolve(response)) as unknown as typeof fetch;
	}

	it("resolves silently when the server returns a 4xx (poison drop)", async () => {
		mockFetch(422, { detail: "Validation failed", code: "VALIDATION_ERROR" });
		// Should NOT throw — drainPending interprets that as
		// "drained successfully" and removes the mutation.
		await expect(replayPoisonAware(mutation)).resolves.toBeUndefined();
		// And the drop is logged so devs can spot it.
		expect(consoleWarnSpy).toHaveBeenCalled();
	});

	it("drops on a 4xx that will never succeed", async () => {
		// 400 / 404 / a plain 409 — the server saying "this won't
		// succeed, stop retrying", so we drop and continue.
		for (const status of [400, 404, 409]) {
			mockFetch(status, { detail: "no", code: "CONFLICT" });
			await expect(replayPoisonAware(mutation)).resolves.toBeUndefined();
		}
	});

	it("keeps a write the server refused for a reason that passes", async () => {
		// 401 and 403 are a sign-in to mend, not a write to abandon; 408
		// and 429 are the server's own pace. Dropping these threw the
		// write away because the session had lapsed, or because the user
		// was writing quickly (#376).
		for (const status of [401, 403, 408, 429]) {
			mockFetch(status, { detail: "later" });
			await expect(replayPoisonAware(mutation)).rejects.toBeInstanceOf(ApiError);
		}
	});

	it("keeps a write whose first copy is still being handled", async () => {
		// 409 IDEMPOTENT_IN_PROGRESS is the idempotency middleware saying
		// the first copy of this very write is in flight: ask again. It
		// was dropped as a 4xx like any other, which threw the write away
		// at the one moment it was certainly landing (#376).
		mockFetch(409, {
			detail: "A request with this X-Client-Id is in progress",
			code: "IDEMPOTENT_IN_PROGRESS",
		});
		await expect(replayPoisonAware(mutation)).rejects.toBeInstanceOf(ApiError);
		expect(consoleWarnSpy).not.toHaveBeenCalled();
	});

	it("throws on 5xx so the queue keeps the mutation for retry", async () => {
		// Server-side errors (500/502/503) are transient. Throwing
		// keeps the mutation in the queue; the next drain retries.
		mockFetch(503, { detail: "DB unavailable", code: "SERVICE_UNAVAILABLE" });
		await expect(replayPoisonAware(mutation)).rejects.toBeInstanceOf(ApiError);
	});

	it("throws on a network error (TypeError) so the queue keeps the mutation", async () => {
		// fetch throws TypeError when DNS / TCP fails. NOT an
		// ApiError, so the type-check at line `err instanceof ApiError`
		// is false and the error bubbles up — drainPending stops
		// on this branch (the user is genuinely offline).
		globalThis.fetch = vi.fn(() =>
			Promise.reject(new TypeError("Failed to fetch")),
		) as unknown as typeof fetch;
		await expect(replayPoisonAware(mutation)).rejects.toThrow("Failed to fetch");
	});

	it("succeeds quietly on 2xx", async () => {
		// Happy path — the mutation lands and drainPending removes it.
		mockFetch(200, {});
		await expect(replayPoisonAware(mutation)).resolves.toBeUndefined();
		expect(consoleWarnSpy).not.toHaveBeenCalled();
	});
});

describe("the queue and the timer", () => {
	const originalFetch = globalThis.fetch;
	afterEach(async () => {
		globalThis.fetch = originalFetch;
		await clearAll();
	});

	const stop = (accountId?: string) =>
		enqueueMutation({
			method: "POST",
			path: "/api/projects/stop",
			body: {},
			clientId: "c1",
			accountId,
		});
	const answer = (status: number, code: string) => {
		globalThis.fetch = vi.fn(async () => Response.json({ detail: "no", code }, { status }));
	};

	it("waits for an own stop alone, and tells how it was answered", async () => {
		const replayed = vi.fn();
		const off = onReplayed(replayed);

		// Another account's stays in the queue, maybe for ever.
		await stop("somebody-else");
		answer(503, "DOWN");
		await stop();
		notifySyncWork();
		await vi.waitFor(() => expect(globalThis.fetch).toHaveBeenCalled());
		await vi.waitFor(() => expect(timerWriteWaits()).toBe(true));
		// Nor does it count as one of this person's.
		const { result, unmount } = renderHook(() => useSyncStatus());
		expect(result.current.pendingCount).toBe(1);
		unmount();
		expect(replayed).not.toHaveBeenCalled();

		answer(409, "TIMER_CHANGED");
		await vi.waitFor(() => {
			notifySyncWork();
			expect(replayed).toHaveBeenCalledWith({
				refused: expect.objectContaining({ code: "TIMER_CHANGED" }),
			});
		});
		expect(timerWriteWaits()).toBe(false);
		off();
	});

	it("sends a stop kept from an ended session once its own account is back in the app", async () => {
		const as = (sub: string | null) => {
			const token = sub && `h.${btoa(JSON.stringify({ sub }))}.s`;
			provideSession({
				getToken: () => token,
				getUserKey: () => null,
				subscribe: () => () => {},
				clear: () => {},
				signOut: async () => {},
			});
		};
		const sent = vi.fn(async (_url: string, _init: RequestInit) => Response.json({}));
		globalThis.fetch = sent as unknown as typeof fetch;
		const body = { time: "2026-12-15T17:00:00Z", expected: { project_id: "a", start: "x" } };
		await enqueueMutation({
			method: "POST",
			path: "/api/projects/stop",
			body,
			clientId: "c1",
			accountId: "u-1",
		});

		for (const other of [null, "u-2"]) {
			as(other);
			const { unmount } = renderHook(() => useSyncEngine());
			await new Promise((resolve) => setTimeout(resolve, 50));
			unmount();
		}
		expect(sent).not.toHaveBeenCalled();

		// No page load in between: the engine has been running since the first of them.
		as("u-1");
		const { unmount } = renderHook(() => useSyncEngine());
		await vi.waitFor(async () => expect(await listPending()).toHaveLength(0));
		expect(sent).toHaveBeenCalledOnce();
		expect(sent.mock.calls[0][0]).toContain("/api/projects/stop");
		expect(JSON.parse(String(sent.mock.calls[0][1].body))).toEqual(body);
		unmount();
		as(null);
	});
});
