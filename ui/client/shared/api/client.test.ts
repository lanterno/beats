/**
 * Tests for the shared API client. Locks in the contract that
 * matters most for end-to-end UX: the API's unified error envelope
 * (`{detail, code, fields?}`) lands on a typed ApiError that forms
 * and toasts can read structurally — and the rendered `err.message`
 * carries enough detail that a caller who just shows the message
 * gets useful feedback.
 *
 * The 422 path is the one that broke silently before this test
 * file existed: validation errors landed on the wire with the
 * fields[] array, but ApiError dropped them, so a form showing
 * `err.message` would say only "Validation failed for 2 fields"
 * with no indication of which.
 */
import "fake-indexeddb/auto";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { provideSession, type SessionPort } from "@/shared/session";
import { clearAll, enqueueMutation, listPending } from "../lib/mutationQueue";
import { resetSuspensionForTests, suspensionNotice } from "../lib/suspension";
import { ApiError, type ApiErrorField, apiClient, apiMutate, describeError } from "./client";

const signedOutPort: SessionPort = {
	getToken: () => null,
	getUserKey: () => null,
	subscribe: () => () => {},
	clear: () => {},
	signOut: async () => {},
};

const originalFetch = globalThis.fetch;

afterEach(() => {
	globalThis.fetch = originalFetch;
	vi.restoreAllMocks();
});

function mockFetchOnce(
	status: number,
	body: unknown,
	init?: { ok?: boolean; statusText?: string },
) {
	const response = {
		ok: init?.ok ?? status < 400,
		status,
		statusText: init?.statusText ?? "",
		json: () => Promise.resolve(body),
	} as Response;
	globalThis.fetch = vi.fn(() => Promise.resolve(response)) as unknown as typeof fetch;
}

function mockFetchOnceNonJson(status: number, statusText = "") {
	// Simulates a proxy 502 that returns HTML instead of JSON. The
	// client should still produce a usable ApiError rather than crash
	// on the JSON decode.
	const response = {
		ok: false,
		status,
		statusText,
		json: () => Promise.reject(new Error("not json")),
	} as Response;
	globalThis.fetch = vi.fn(() => Promise.resolve(response)) as unknown as typeof fetch;
}

describe("apiClient — error handling", () => {
	it("parses {detail, code} from the API error envelope onto ApiError", async () => {
		mockFetchOnce(404, { detail: "Project not found", code: "PROJECT_NOT_FOUND" });

		await expect(apiClient("/api/projects/missing")).rejects.toMatchObject({
			statusCode: 404,
			code: "PROJECT_NOT_FOUND",
			message: "Project not found",
		});
	});

	it("surfaces fields[] on 422 validation errors and renders them in err.message", async () => {
		// The whole point of this iteration: a form caller reading
		// err.message should see WHICH fields failed, not just
		// "Validation failed for 2 fields".
		const fields: ApiErrorField[] = [
			{ path: "name", message: "field required", type: "missing" },
			{ path: "email", message: "invalid format", type: "value_error" },
		];
		mockFetchOnce(422, {
			detail: "Validation failed for 2 fields",
			code: "VALIDATION_ERROR",
			fields,
		});

		try {
			await apiClient("/api/projects", { method: "POST", body: "{}" });
			throw new Error("expected rejection");
		} catch (err) {
			expect(err).toBeInstanceOf(ApiError);
			const apiErr = err as ApiError;
			expect(apiErr.statusCode).toBe(422);
			expect(apiErr.code).toBe("VALIDATION_ERROR");
			expect(apiErr.fields).toEqual(fields);
			expect(apiErr.isValidationError()).toBe(true);
			// Rendered message includes the field details so the
			// generic "show err.message" path is informative.
			expect(apiErr.message).toContain("name (field required)");
			expect(apiErr.message).toContain("email (invalid format)");
			expect(apiErr.message.startsWith("Validation failed for 2 fields")).toBe(true);
		}
	});

	it("falls back to status text when the body has no detail", async () => {
		mockFetchOnce(500, {}, { statusText: "Internal Server Error" });

		await expect(apiClient("/api/anything")).rejects.toMatchObject({
			statusCode: 500,
			message: "Request failed: Internal Server Error",
			fields: undefined,
		});
	});

	it("survives a non-JSON error body without crashing on the decode", async () => {
		mockFetchOnceNonJson(502, "Bad Gateway");

		await expect(apiClient("/api/anything")).rejects.toMatchObject({
			statusCode: 502,
			message: "Request failed: Bad Gateway",
		});
	});

	it("does not attach fields when the body's fields key is not an array", async () => {
		// Defensive: a non-array `fields` (older API, hand-crafted error)
		// must not crash the array-pathway. We just skip it.
		mockFetchOnce(400, { detail: "Bad request", code: "BAD_REQUEST", fields: "not an array" });

		const err = (await apiClient("/api/anything").catch((e) => e)) as ApiError;
		expect(err).toBeInstanceOf(ApiError);
		expect(err.fields).toBeUndefined();
		expect(err.message).toBe("Bad request");
	});

	it("does not append empty field-detail garbage when each field is blank", async () => {
		// If the server hand-crafted an envelope with empty path AND
		// message in every entry (shouldn't happen in practice, but
		// shouldn't break us either), the rendered message stays clean.
		mockFetchOnce(422, {
			detail: "Validation failed",
			code: "VALIDATION_ERROR",
			fields: [{ path: "", message: "", type: "" }],
		});

		const err = (await apiClient("/api/anything").catch((e) => e)) as ApiError;
		expect(err.message).toBe("Validation failed");
	});
});

describe("ApiError predicates", () => {
	it("isValidationError returns true for 422 only", () => {
		expect(new ApiError(422, "x").isValidationError()).toBe(true);
		expect(new ApiError(400, "x").isValidationError()).toBe(false);
		expect(new ApiError(500, "x").isValidationError()).toBe(false);
	});

	it("existing predicates still match their status codes", () => {
		expect(new ApiError(404, "x").isNotFound()).toBe(true);
		expect(new ApiError(401, "x").isUnauthorized()).toBe(true);
		expect(new ApiError(409, "x").isConflict()).toBe(true);
		expect(new ApiError(400, "x").isBadRequest()).toBe(true);
	});
});

describe("a 401", () => {
	const replace = vi.fn();
	const clear = vi.fn();
	beforeEach(() => {
		replace.mockReset();
		clear.mockReset();
		vi.stubGlobal("location", { ...window.location, pathname: "/app", replace });
	});
	afterEach(() => {
		vi.unstubAllGlobals();
		asWhoever(null);
	});
	const asWhoever = (token: string | null) =>
		provideSession({
			getToken: () => token,
			getUserKey: () => null,
			subscribe: () => () => {},
			clear,
			signOut: async () => {},
		});

	it("ends the session it was sent with, and leads to signing in", async () => {
		asWhoever("expired");
		mockFetchOnce(401, { detail: "Token expired", code: "UNAUTHORIZED" });
		await expect(apiClient("/api/anything")).rejects.toThrow("Token expired");
		expect(clear).toHaveBeenCalled();
		expect(replace).toHaveBeenCalledWith("/sign-in");
	});

	it("is its caller's to tell where there was no session", async () => {
		// A provider's refused sign-in used to lead home without a word.
		asWhoever(null);
		mockFetchOnce(401, { detail: "Google didn't confirm this.", code: "SSO_REJECTED" });
		await expect(apiClient("/api/auth/sso/complete")).rejects.toMatchObject({
			code: "SSO_REJECTED",
			message: "Google didn't confirm this.",
		});
		expect(clear).not.toHaveBeenCalled();
		expect(replace).not.toHaveBeenCalled();
	});
});

// apiMutate is the offline-aware mutation wrapper used by every
// write path (timer start/stop, beat update, intentions, …). The
// "queue vs throw" decision is the load-bearing contract: a 4xx
// reached the server and queueing it would compound user errors,
// while a TypeError means the request never went out and queueing
// is the whole point. These tests pin both branches so a refactor
// of isNetworkError can't silently flip them.
describe("apiMutate — queue vs throw", () => {
	beforeEach(async () => {
		// fake-indexeddb persists across tests in the same file; wipe
		// the queue so each case starts from zero pending mutations.
		await clearAll();
	});

	it("returns status:'sent' with the response body on a 200", async () => {
		mockFetchOnce(200, { id: "p1", name: "Beats" });

		const result = await apiMutate<{ id: string }>("POST", "/api/projects", {
			name: "Beats",
		});

		expect(result.status).toBe("sent");
		expect(result.data).toEqual({ id: "p1", name: "Beats" });
		expect(result.clientId.length).toBeGreaterThan(8);
		expect(await listPending()).toHaveLength(0);
	});

	it("attaches X-Client-Id by default for server-side idempotency", async () => {
		// The sync engine relies on this header so a replayed mutation
		// doesn't double-write. Default is on; opt-out via
		// `idempotent: false`.
		const fetchSpy = vi.fn(async () => ({
			ok: true,
			status: 200,
			statusText: "",
			json: () => Promise.resolve({}),
		}));
		globalThis.fetch = fetchSpy as unknown as typeof fetch;

		await apiMutate("POST", "/api/timer/start", {});

		const init1 = (fetchSpy.mock.calls[0] as unknown as [string, RequestInit])[1];
		const headers = init1.headers as Record<string, string>;
		expect(headers["X-Client-Id"]).toBeTruthy();
	});

	it("omits X-Client-Id when idempotent:false is set", async () => {
		const fetchSpy = vi.fn(async () => ({
			ok: true,
			status: 200,
			statusText: "",
			json: () => Promise.resolve({}),
		}));
		globalThis.fetch = fetchSpy as unknown as typeof fetch;

		await apiMutate("POST", "/api/anything", {}, { idempotent: false });

		const init2 = (fetchSpy.mock.calls[0] as unknown as [string, RequestInit])[1];
		const headers = (init2.headers ?? {}) as Record<string, string>;
		expect(headers["X-Client-Id"]).toBeUndefined();
	});

	it("throws ApiError on 4xx and does NOT queue (request reached the server)", async () => {
		// The whole reason apiMutate distinguishes network failure
		// from response failure: queueing a 400 would replay it
		// every reconnect and burn the user with the same error
		// repeatedly. Lock the throw-not-queue branch.
		mockFetchOnce(400, { detail: "name too short", code: "VALIDATION_ERROR" });

		await expect(apiMutate("POST", "/api/projects", { name: "" })).rejects.toBeInstanceOf(ApiError);
		expect(await listPending()).toHaveLength(0);
	});

	it("queues on TypeError (network unreachable) instead of throwing", async () => {
		// fetch() throws a TypeError when DNS fails or there's no
		// connectivity. apiMutate catches this and writes the
		// mutation to IndexedDB; the sync engine drains it on
		// reconnect.
		globalThis.fetch = vi.fn(() =>
			Promise.reject(new TypeError("Failed to fetch")),
		) as unknown as typeof fetch;

		const result = await apiMutate("POST", "/api/timer/start", { project_id: "p1" });

		expect(result.status).toBe("queued");
		expect(result.data).toBeUndefined();
		expect(result.queueError).toBeUndefined();

		const pending = await listPending();
		expect(pending).toHaveLength(1);
		expect(pending[0].method).toBe("POST");
		expect(pending[0].path).toBe("/api/timer/start");
		expect(pending[0].body).toEqual({ project_id: "p1" });
		expect(pending[0].clientId).toBe(result.clientId);
	});

	it("queues a write that got no answer in time, and lets go of its request", async () => {
		const timeout = vi.spyOn(AbortSignal, "timeout").mockImplementation(() => {
			const control = new AbortController();
			queueMicrotask(() => control.abort(new DOMException("Timed out", "TimeoutError")));
			return control.signal;
		});
		global.fetch = vi.fn(
			(_url, init) =>
				new Promise<Response>((_, reject) => {
					init?.signal?.addEventListener("abort", () => reject(init.signal?.reason));
				}),
		) as typeof fetch;
		const result = await apiMutate("POST", "/api/projects/a/start", {});
		expect(result.status).toBe("queued");
		timeout.mockRestore();
	});

	it("respects queueOnFailure:false by throwing the network error", async () => {
		// Some callers (e.g. an explicit "save & retry" UI button)
		// want to handle the failure inline rather than silently
		// queue. Opt-out path.
		const networkErr = new TypeError("Failed to fetch");
		globalThis.fetch = vi.fn(() => Promise.reject(networkErr)) as unknown as typeof fetch;

		await expect(apiMutate("POST", "/api/anything", {}, { queueOnFailure: false })).rejects.toThrow(
			"Failed to fetch",
		);
		expect(await listPending()).toHaveLength(0);
	});

	it("joins the back of the queue rather than overtaking what waits", async () => {
		// A write sent now while earlier writes wait lands before them:
		// a new start before a queued stop, an edit before the create it
		// edits, and the API sees a day in an order nobody made it in
		// (#376). The companion has queued behind its queue since #372;
		// the web did not.
		globalThis.fetch = vi.fn(() =>
			Promise.reject(new TypeError("Failed to fetch")),
		) as unknown as typeof fetch;
		await apiMutate("POST", "/api/projects/p1/stop", { time: "2026-10-30T09:00:00Z" });

		// Back online, but the stop is still waiting its turn.
		const fetchSpy = vi.fn(async () => ({
			ok: true,
			status: 200,
			statusText: "",
			json: () => Promise.resolve({}),
		}));
		globalThis.fetch = fetchSpy as unknown as typeof fetch;
		const result = await apiMutate("POST", "/api/projects/p2/start", {
			time: "2026-10-30T09:05:00Z",
		});

		expect(result.status).toBe("queued");
		expect(fetchSpy).not.toHaveBeenCalled();
		expect((await listPending()).map((m) => m.path)).toEqual([
			"/api/projects/p1/stop",
			"/api/projects/p2/start",
		]);
	});

	it("sends straight out when nothing is waiting", async () => {
		const fetchSpy = vi.fn(async () => ({
			ok: true,
			status: 200,
			statusText: "",
			json: () => Promise.resolve({}),
		}));
		globalThis.fetch = fetchSpy as unknown as typeof fetch;

		const result = await apiMutate("POST", "/api/projects/p1/start", {});

		expect(result.status).toBe("sent");
		expect(fetchSpy).toHaveBeenCalledTimes(1);
	});

	it("still sends when the caller opted out of queueing", async () => {
		// queueOnFailure:false asks for the answer now and gets to keep
		// asking; it is not made to wait behind a queue it never joins.
		globalThis.fetch = vi.fn(() =>
			Promise.reject(new TypeError("Failed to fetch")),
		) as unknown as typeof fetch;
		await apiMutate("POST", "/api/projects/p1/stop", {});

		mockFetchOnce(200, { ok: true });
		const result = await apiMutate("POST", "/api/anything", {}, { queueOnFailure: false });

		expect(result.status).toBe("sent");
		expect(await listPending()).toHaveLength(1);
	});

	it("uses caller-supplied clientId verbatim (so retries dedupe)", async () => {
		// The sync engine reuses the original clientId when replaying
		// — letting the caller pin the id is the contract that
		// makes retry-after-queue safe.
		mockFetchOnce(200, {});

		const result = await apiMutate("POST", "/api/anything", {}, { clientId: "fixed-123" });

		expect(result.clientId).toBe("fixed-123");
	});
});

// describeError is the small helper toasts call from `onError`
// handlers. The whole reason for it: ApiError's `message` already
// includes detail + code + 422 fields[] suffix, so passing
// err.message through is exactly what we want — but we need a
// fallback for non-Error values (a thrown string, a stuck-in-the-
// rare-corners undefined).
describe("describeError", () => {
	it("returns ApiError.message verbatim (with all the envelope detail)", () => {
		const err = new ApiError(404, "Project archived [PROJECT_ARCHIVED]", "PROJECT_ARCHIVED");
		expect(describeError(err, "Failed to save")).toBe("Project archived [PROJECT_ARCHIVED]");
	});

	it("returns plain Error.message verbatim", () => {
		// Non-API errors (a manual `new Error(...)`) still have a
		// useful message; surface it.
		expect(describeError(new Error("Failed to fetch"), "x")).toBe("Failed to fetch");
	});

	it("says that the server was not reached, where the browser says 'Failed to fetch'", () => {
		const said = "Can't reach the server. Check your connection and try again.";
		expect(describeError(new TypeError("Failed to fetch"), "x")).toBe(said);
		// An answer of the API's is told as it is, whatever the browser thinks of the network.
		vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
		expect(describeError(new ApiError(409, "This month is approved."), "x")).toBe(
			"This month is approved.",
		);
	});

	it("falls back when the value is not an Error", () => {
		// Defensive: a thrown string or undefined would become "[object
		// Object]" or "undefined" if we naively String()'d it. Use the
		// generic toast text instead.
		expect(describeError("oops", "Failed to save")).toBe("Failed to save");
		expect(describeError(undefined, "Failed to save")).toBe("Failed to save");
		expect(describeError(null, "Failed to save")).toBe("Failed to save");
		expect(describeError({ detail: "wat" }, "Failed to save")).toBe("Failed to save");
	});

	it("falls back when an Error has an empty message", () => {
		// An exotic case (`throw new Error()`) — the empty message would
		// produce a blank toast, which reads worse than the fallback.
		expect(describeError(new Error(""), "Failed to save")).toBe("Failed to save");
	});
});

// A suspension is not an expired session: the person is told why, in the
// API's words, and nothing redirects them into a sign-in loop
// (docs/account-controls.md).
describe("apiClient — 403 ACCOUNT_SUSPENDED side effect", () => {
	beforeEach(() => {
		resetSuspensionForTests();
		Object.defineProperty(window, "location", {
			configurable: true,
			value: { ...window.location, replace: vi.fn() },
		});
	});

	afterEach(() => {
		resetSuspensionForTests();
		provideSession(signedOutPort);
	});

	it("records the API's sentence, ends the session, and does not redirect", async () => {
		const clear = vi.fn();
		provideSession({ ...signedOutPort, clear });
		const detail =
			"This account is suspended. Write to op@example.test from this account's address.";
		mockFetchOnce(403, { detail, code: "ACCOUNT_SUSPENDED" });

		const err = (await apiClient("/api/projects/").catch((e) => e)) as ApiError;

		expect(err).toBeInstanceOf(ApiError);
		expect(err.code).toBe("ACCOUNT_SUSPENDED");
		expect(suspensionNotice()).toBe(detail);
		expect(clear).toHaveBeenCalled();
		expect(window.location.replace).not.toHaveBeenCalled();
	});

	it("an ordinary 403 records nothing", async () => {
		mockFetchOnce(403, { detail: "Not an owner", code: "FORBIDDEN" });
		await apiClient("/api/anything").catch(() => {});
		expect(suspensionNotice()).toBeNull();
	});
});

describe("apiMutate — the queued write carries its account", () => {
	beforeEach(async () => {
		await clearAll();
	});

	afterEach(() => {
		provideSession(signedOutPort);
	});

	it("stamps the token's sub on a write queued by a network failure", async () => {
		// A JWT-shaped token whose payload carries sub: the stamp is read
		// synchronously off it, not off /me, which may not have answered yet.
		const payload = btoa(JSON.stringify({ sub: "u-1" }));
		provideSession({ ...signedOutPort, getToken: () => `h.${payload}.s` });
		globalThis.fetch = vi.fn(() =>
			Promise.reject(new TypeError("Failed to fetch")),
		) as unknown as typeof fetch;

		const result = await apiMutate("POST", "/api/beats/", { x: 1 });

		expect(result.status).toBe("queued");
		const pending = await listPending();
		expect(pending).toHaveLength(1);
		expect(pending[0].accountId).toBe("u-1");
	});
});

// An hour's session can end with the page open. The stop pressed then is the end of
// somebody's working day, so it waits for them to sign in again.
describe("apiMutate — a session that has ended", () => {
	const tokenOf = (sub: string) => `h.${btoa(JSON.stringify({ sub }))}.s`;
	const stop = { time: "2026-12-15T17:00:00Z", expected: { project_id: "a", start: "x" } };
	const replace = vi.fn();
	let held: string | null;

	beforeEach(async () => {
		await clearAll();
		replace.mockReset();
		vi.stubGlobal("location", { ...window.location, pathname: "/app", replace });
		held = tokenOf("u-1");
		mockFetchOnce(401, { detail: "Authentication required.", code: "UNAUTHORIZED" });
	});
	afterEach(() => {
		vi.unstubAllGlobals();
		provideSession(signedOutPort);
	});

	/** As the auth store does it: asking for a token that has ended lets go of it. */
	const signedIn = (inTime: boolean) =>
		provideSession({
			...signedOutPort,
			heldToken: () => held,
			getToken: () => {
				if (!inTime) held = null;
				return held;
			},
			clear: () => {
				held = null;
			},
		});

	it.each([
		["the browser knows of", false],
		["only the API knows of", true],
	])("queues a stop for the account it was made in, after an end %s", async (_, inTime) => {
		signedIn(inTime);
		const result = await apiMutate("POST", "/api/projects/stop", stop);
		expect(result).toMatchObject({ status: "queued", signedOut: true });
		expect(await listPending()).toMatchObject([
			{ path: "/api/projects/stop", body: stop, accountId: "u-1" },
		]);
		// A page load would take the sentence about it away; the app leads to sign in itself.
		expect(held).toBeNull();
		expect(replace).not.toHaveBeenCalled();
	});

	it("loses no stop to what the page asks for beside it, nor to its own drawing", async () => {
		signedIn(true);
		let refuseStop = () => {};
		const refused = () => Response.json({ detail: "no" }, { status: 401 });
		globalThis.fetch = vi.fn((url: string) =>
			url.endsWith("/stop")
				? new Promise((resolve) => (refuseStop = () => resolve(refused())))
				: Promise.resolve(refused()),
		) as unknown as typeof fetch;
		const stopping = apiMutate("POST", "/api/projects/stop", stop);
		await vi.waitFor(() => expect(globalThis.fetch).toHaveBeenCalled());
		// Stopping makes the home page ask for a suggestion, and that is refused first.
		await expect(apiClient("/api/signals/pending-suggestions")).rejects.toThrow();
		expect(held).toBeNull();
		refuseStop();
		expect(await stopping).toMatchObject({ status: "queued", signedOut: true });
		expect(replace).not.toHaveBeenCalled();

		// Behind another write, the session is let go of before the stop's turn comes.
		held = tokenOf("u-1");
		let answered = () => {};
		const after = new Promise<void>((resolve) => (answered = resolve));
		const behind = apiMutate("POST", "/api/projects/stop", stop, { after });
		held = null;
		answered();
		expect(await behind).toMatchObject({ status: "queued", signedOut: true });
		expect(await listPending()).toMatchObject([{ accountId: "u-1" }, { accountId: "u-1" }]);

		// With no stop on its way a refusal leads to signing in as before.
		held = tokenOf("u-1");
		await expect(apiClient("/api/projects/")).rejects.toThrow();
		expect(replace).toHaveBeenCalledWith("/sign-in");
	});

	it.each([
		["a start", "/api/projects/a/start", { time: stop.time }],
		["a switch", "/api/projects/a/switch", { time: stop.time }],
		["a stop that names no timer", "/api/projects/stop", { time: stop.time }],
	])("does not queue %s, even behind what another account left", async (_, path, body) => {
		await enqueueMutation({
			method: "POST",
			path: "/x",
			body: {},
			clientId: "c",
			accountId: "u-2",
		});
		signedIn(false);
		await expect(apiMutate("POST", path, body)).rejects.toMatchObject({ statusCode: 401 });
		expect(await listPending()).toHaveLength(1);
	});
});
