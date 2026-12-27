import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Build a fake JWT with a given exp timestamp (seconds since epoch).
function fakeJwt(exp: number): string {
	const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" }));
	const payload = btoa(JSON.stringify({ sub: "user-1", exp, type: "session" }));
	return `${header}.${payload}.fake-signature`;
}

describe("authStore token expiry", () => {
	let store: typeof import("./authStore");

	beforeEach(async () => {
		localStorage.clear();
		// Re-import to reset module-level state
		vi.resetModules();
		store = await import("./authStore");
	});

	afterEach(() => {
		localStorage.clear();
	});

	it("getSessionToken returns null when token is expired", () => {
		const expiredExp = Math.floor(Date.now() / 1000) - 120; // 2 min ago
		const token = fakeJwt(expiredExp);
		store.setSessionToken(token);

		expect(store.getSessionToken()).toBeNull();
		expect(store.isAuthenticated()).toBe(false);
	});

	it("getSessionToken returns null when token expires within buffer window", () => {
		const almostExpiredExp = Math.floor(Date.now() / 1000) + 30; // 30s from now (< 60s buffer)
		const token = fakeJwt(almostExpiredExp);
		store.setSessionToken(token);

		expect(store.getSessionToken()).toBeNull();
	});

	it("getSessionToken returns token when it is still valid", () => {
		const validExp = Math.floor(Date.now() / 1000) + 3600; // 1h from now
		const token = fakeJwt(validExp);
		store.setSessionToken(token);

		expect(store.getSessionToken()).toBe(token);
	});

	it("getSessionToken returns null for malformed token", () => {
		store.setSessionToken("not-a-jwt");

		expect(store.getSessionToken()).toBeNull();
	});

	it("clearSessionToken clears auth state", () => {
		const validExp = Math.floor(Date.now() / 1000) + 3600;
		store.setSessionToken(fakeJwt(validExp));
		expect(store.isAuthenticated()).toBe(true);

		store.clearSessionToken();
		expect(store.getSessionToken()).toBeNull();
		expect(store.isAuthenticated()).toBe(false);
	});
});

// Only the API saying the session is over (a 401) ends it. A network error or
// a 5xx is the API being down, and signing everyone out of an outage would
// leave them a passkey ceremony away from their timer once it is back.
describe("authStore through an API outage", () => {
	let store: typeof import("./authStore");
	const token = fakeJwt(Math.floor(Date.now() / 1000) + 3600);
	const me = { email: "a@example.com", display_name: null, identities: [], sso_provisioned: false };
	const json = (status: number, body: unknown) =>
		new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

	beforeEach(async () => {
		localStorage.clear();
		vi.resetModules();
		// A 401 sends the browser home; jsdom cannot navigate.
		Object.defineProperty(window, "location", {
			configurable: true,
			value: { ...window.location, replace: vi.fn() },
		});
		store = await import("./authStore");
		// Wired as app/session.ts wires it, so the API client's 401 reaches the store.
		const { provideSession } = await import("@/shared/session");
		provideSession({
			getToken: store.getSessionToken,
			getUserKey: store.getAuthUserKey,
			subscribe: store.subscribeToAuth,
			replaced: store.replacedToken,
			clear: store.dropSessionToken,
			signOut: async () => {},
		});
	});

	afterEach(() => {
		store.clearSessionToken();
		vi.unstubAllGlobals();
		vi.useRealTimers();
		localStorage.clear();
	});

	it("ends the session when /me answers 401", async () => {
		localStorage.setItem("beats_session_token", token);
		vi.stubGlobal(
			"fetch",
			vi.fn(async () => json(401, { detail: "Token expired", code: "UNAUTHORIZED" })),
		);
		await store.initializeAuth();
		expect(store.isAuthenticated()).toBe(false);
		expect(localStorage.getItem("beats_session_token")).toBeNull();
	});

	it.each([
		["the network fails", () => Promise.reject(new TypeError("Failed to fetch"))],
		["the API answers 503", async () => json(503, { detail: "Unavailable" })],
	])("keeps the session when %s, and asks /me again", async (_, failure) => {
		vi.useFakeTimers();
		localStorage.setItem("beats_session_token", token);
		const fetchMock = vi.fn(failure);
		vi.stubGlobal("fetch", fetchMock);

		await store.initializeAuth();
		expect(store.isAuthenticated()).toBe(true);
		expect(store.getSessionToken()).toBe(token);
		expect(localStorage.getItem("beats_session_token")).toBe(token);

		fetchMock.mockImplementation(async () => json(200, me));
		await vi.advanceTimersByTimeAsync(30_000);
		await vi.waitFor(() => expect(store.getAuthUserKey()).toBe("user-1"));
	});

	it("keeps the session when a refresh meets a failing API, and ends it when the refresh is refused", async () => {
		vi.useFakeTimers();
		// Four minutes left: inside the five the refresh is scheduled ahead by.
		const expiring = fakeJwt(Math.floor(Date.now() / 1000) + 240);
		localStorage.setItem("beats_session_token", expiring);
		let refresh = 503;
		vi.stubGlobal(
			"fetch",
			vi.fn(async (url: string) =>
				String(url).endsWith("/api/account/refresh")
					? json(refresh, { detail: "No", code: refresh === 401 ? "UNAUTHORIZED" : "UNAVAILABLE" })
					: json(200, me),
			),
		);

		await store.initializeAuth();
		await vi.advanceTimersByTimeAsync(0);
		expect(store.isAuthenticated()).toBe(true);
		expect(store.getSessionToken()).toBe(expiring);

		refresh = 401;
		await vi.advanceTimersByTimeAsync(30_000);
		await vi.waitFor(() => expect(store.isAuthenticated()).toBe(false));
	});
});

// A call that brings a new token has ended the old one before it answers, here and in
// every other tab. Nobody is signed out by what was still under way with the old one:
// turning the authenticator app on would lose its recovery codes with the page.
describe("a token with another in its place", () => {
	const exp = Math.floor(Date.now() / 1000) + 3600;
	const [old, next] = [fakeJwt(exp), fakeJwt(exp + 1)];
	const json = (status: number, body: unknown) =>
		new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
	const replace = vi.fn();
	let turnOn: (answer: Response) => void;
	const sent = vi.fn();

	async function aTab() {
		vi.resetModules();
		const store = await import("./authStore");
		const { provideSession } = await import("@/shared/session");
		provideSession({
			getToken: store.getSessionToken,
			getUserKey: store.getAuthUserKey,
			subscribe: store.subscribeToAuth,
			replaced: store.replacedToken,
			clear: store.dropSessionToken,
			signOut: async () => {},
		});
		const { get } = await import("@/shared/api");
		const { turnOnApp } = await import("../api/authApi");
		return { store, get, turnOnApp };
	}

	beforeEach(() => {
		localStorage.clear();
		replace.mockClear();
		sent.mockClear();
		Object.defineProperty(window, "location", {
			configurable: true,
			value: { ...window.location, replace },
		});
		const answered = new Promise<Response>((resolve) => {
			turnOn = resolve;
		});
		vi.stubGlobal("fetch", (url: string, { headers }: { headers: Record<string, string> }) => {
			if (url.endsWith("/turn-on")) {
				sent();
				return answered;
			}
			return Promise.resolve(
				headers.Authorization === `Bearer ${next}`
					? json(200, { fine: true })
					: json(401, { detail: "Revoked", code: "UNAUTHORIZED" }),
			);
		});
	});
	afterEach(() => {
		vi.unstubAllGlobals();
		localStorage.clear();
	});

	it("waits for the new one while it is on its way, and asks again with it", async () => {
		const { store, get, turnOnApp } = await aTab();
		store.setSessionToken(old);
		const codes = turnOnApp("sealed", "123456");
		await vi.waitFor(() => expect(sent).toHaveBeenCalled());
		const poll = get("/api/timer/status");
		await new Promise((resolve) => setTimeout(resolve, 20));
		expect(store.getSessionToken()).toBe(old);

		turnOn(json(200, { recovery_codes: ["A"], token: next }));
		expect(await codes).toEqual(["A"]);
		expect(await poll).toEqual({ fine: true });
		expect(replace).not.toHaveBeenCalled();
	});

	it("ends the session where the new one never came", async () => {
		const { store, get, turnOnApp } = await aTab();
		store.setSessionToken(old);
		const codes = turnOnApp("sealed", "123456");
		await vi.waitFor(() => expect(sent).toHaveBeenCalled());
		const poll = get("/api/timer/status");
		turnOn(json(401, { detail: "Revoked", code: "UNAUTHORIZED" }));
		await expect(codes).rejects.toThrow("Revoked");
		await expect(poll).rejects.toThrow("Revoked");
		expect(store.isAuthenticated()).toBe(false);
		expect(replace).toHaveBeenCalledWith("/sign-in");
	});

	it("is taken up from the tab that stored it, and only for the same account", async () => {
		const { store, get } = await aTab();
		store.setSessionToken(old);
		localStorage.setItem("beats_session_token", next);
		expect(await get("/api/timer/status")).toEqual({ fine: true });
		expect(store.getSessionToken()).toBe(next);

		const other = next.replace(/\..*\./, `.${btoa(JSON.stringify({ sub: "user-2", exp }))}.`);
		store.setSessionToken(old);
		localStorage.setItem("beats_session_token", other);
		await expect(get("/api/timer/status")).rejects.toThrow("Revoked");
		expect(store.isAuthenticated()).toBe(false);
		// Theirs, who signed in over there.
		expect(localStorage.getItem("beats_session_token")).toBe(other);
	});
});

describe("a token that stays signed in", () => {
	const DAY = 24 * 60 * 60;
	const made = (iat: number) =>
		`h.${btoa(JSON.stringify({ sub: "user-1", iat, exp: iat + 30 * DAY, stay: true }))}.s`;
	const now = () => Math.floor(Date.now() / 1000);
	let store: typeof import("./authStore");
	let refreshed: string[];

	beforeEach(async () => {
		vi.useFakeTimers();
		localStorage.clear();
		vi.resetModules();
		refreshed = [];
		store = await import("./authStore");
		const { provideSession } = await import("@/shared/session");
		provideSession({
			getToken: store.getSessionToken,
			getUserKey: store.getAuthUserKey,
			subscribe: store.subscribeToAuth,
			clear: store.dropSessionToken,
			signOut: async () => {},
		});
		vi.stubGlobal("fetch", async () => {
			const token = made(now());
			refreshed.push(token);
			return new Response(JSON.stringify({ token }), { status: 200 });
		});
	});
	afterEach(() => {
		store.clearSessionToken();
		vi.unstubAllGlobals();
		vi.useRealTimers();
		localStorage.clear();
	});

	// A timer set for all of the 30 days would overflow, and go off at once, for ever.
	it("is swapped once a day, and not before", async () => {
		store.setSessionToken(made(now()));
		await vi.advanceTimersByTimeAsync((DAY - 60) * 1000);
		expect(refreshed).toEqual([]);
		await vi.advanceTimersByTimeAsync(120_000);
		expect(refreshed).toHaveLength(1);
		expect(store.getSessionToken()).toBe(refreshed[0]);
	});

	it("is swapped on coming back after some days", async () => {
		store.setSessionToken(made(now() - 12 * DAY));
		await vi.advanceTimersByTimeAsync(0);
		expect(refreshed).toHaveLength(1);
	});

	it("gives way to what another tab stored, or that tab would bring it back", () => {
		store.setSessionToken(made(now()));
		const hour = fakeJwt(now() + 3600);
		localStorage.setItem("beats_session_token", hour);
		window.dispatchEvent(new StorageEvent("storage", { key: "beats_session_token" }));
		expect(store.getSessionToken()).toBe(hour);
	});

	// A tab asleep while another one swapped: were its answer dropped, both would be left
	// with the token it was given for, which the API refuses a minute later.
	it("takes up another tab's token where its own was refused, and swaps no other", async () => {
		const other = made(now());
		const asked: string[] = [];
		vi.stubGlobal("fetch", async (_: string, { headers }: { headers: Record<string, string> }) => {
			asked.push(headers.Authorization);
			return new Response("{}", { status: 401 });
		});
		const { provideSession } = await import("@/shared/session");
		provideSession({
			getToken: store.getSessionToken,
			getUserKey: store.getAuthUserKey,
			subscribe: store.subscribeToAuth,
			replaced: store.replacedToken,
			clear: store.dropSessionToken,
			signOut: async () => {},
		});
		const old = made(now() - 2 * DAY);
		store.setSessionToken(old);
		localStorage.setItem("beats_session_token", other);
		await vi.advanceTimersByTimeAsync(0);
		expect(store.getSessionToken()).toBe(other);
		expect(asked).toEqual([`Bearer ${old}`]);
	});

	it("signs nobody in again whose swap was under way as they signed out", async () => {
		store.setSessionToken(made(now() - 2 * DAY));
		vi.advanceTimersByTime(0);
		store.clearSessionToken();
		await vi.advanceTimersByTimeAsync(0);
		expect(store.isAuthenticated()).toBe(false);
		expect(localStorage.getItem("beats_session_token")).toBeNull();
	});
});

it("finds what was kept under the account's address, once, under its id", async () => {
	localStorage.clear();
	vi.resetModules();
	const store = await import("./authStore");
	localStorage.setItem("beats:project-pins:v1:a@example.com", '["p1"]');
	localStorage.setItem("beats:project-pins:v1:aa@example.com", '["p2"]');
	localStorage.setItem("beats:nudge-switches:v1:a@example.com", "old");
	localStorage.setItem("beats:nudge-switches:v1:user-1", "newer");
	store.setSessionToken(fakeJwt(Math.floor(Date.now() / 1000) + 3600));
	expect(store.getAuthUserKey()).toBeNull();

	store.setUser({ email: "a@example.com", displayName: null });

	expect(store.getAuthUserKey()).toBe("user-1");
	expect(localStorage.getItem("beats:project-pins:v1:user-1")).toBe('["p1"]');
	expect(localStorage.getItem("beats:nudge-switches:v1:user-1")).toBe("newer");
	for (const kept of ["project-pins", "nudge-switches"]) {
		expect(localStorage.getItem(`beats:${kept}:v1:a@example.com`)).toBeNull();
	}
	// Somebody else's, whose address ends the same.
	expect(localStorage.getItem("beats:project-pins:v1:aa@example.com")).toBe('["p2"]');
	store.clearSessionToken();
	localStorage.clear();
});
