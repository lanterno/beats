/**
 * Auth Store
 * Manages authentication state, session tokens, and user info.
 * Uses localStorage for token persistence across browser sessions.
 */
import { useSyncExternalStore } from "react";
import { ApiError } from "@/shared/api";
import { accountIdOf } from "@/shared/session";

const SESSION_TOKEN_KEY = "beats_session_token";

// How long to wait before asking again when the API could not answer.
const RETRY_MS = 30_000;

// Buffer in seconds — treat token as expired this many seconds early so
// in-flight requests don't race against the actual expiry.
const EXPIRY_BUFFER_SECONDS = 60;

// A token that stays signed in lasts 30 days, and is swapped for a new one once a day,
// so that the 30 days begin again with each day the app is opened.
const SWAP_AFTER_SECONDS = 24 * 60 * 60;

/**
 * Decode a JWT payload without signature verification.
 * Returns null if the token is malformed.
 */
function decodeJwtPayload(
	token: string,
): { exp?: number; iat?: number; sub?: string; stay?: boolean } | null {
	try {
		const base64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
		return JSON.parse(atob(base64));
	} catch {
		return null;
	}
}

/**
 * Check if a JWT token is expired (or will expire within the buffer window).
 */
function isTokenExpired(token: string): boolean {
	const payload = decodeJwtPayload(token);
	if (!payload?.exp) return true;
	return Date.now() / 1000 > payload.exp - EXPIRY_BUFFER_SECONDS;
}

export interface UserInfo {
	email: string;
	displayName: string | null;
}

interface AuthState {
	token: string | null;
	isAuthenticated: boolean;
	isLoading: boolean;
	user: UserInfo | null;
}

let state: AuthState = {
	token: null,
	isAuthenticated: false,
	isLoading: true,
	user: null,
};

// Auto-refresh timer handle
let refreshTimer: ReturnType<typeof setTimeout> | null = null;
// The next try at /me, while the API has not answered it
let userTimer: ReturnType<typeof setTimeout> | null = null;

// Subscribers for React's useSyncExternalStore
const listeners = new Set<() => void>();

function emitChange() {
	for (const listener of listeners) {
		listener();
	}
}

/**
 * Whether a failed call means the session is over. Only the API saying so
 * does: a 401 (which the API client has already acted on). A network error
 * or a 5xx says the API is unwell, not that the person is signed out, and
 * ending the session then would sign everyone out of an outage and leave
 * them a passkey ceremony away from their timer.
 */
export function endsSession(error: unknown): boolean {
	return error instanceof ApiError && error.isUnauthorized();
}

// Token Auto-Refresh

/**
 * Swap the token for a fresh one. When the API cannot answer, the token is
 * kept while it lasts and the swap is tried again shortly; past its expiry
 * `getSessionToken` ends the session anyway, since the API would refuse it.
 */
async function refreshSession(): Promise<void> {
	const { refreshToken } = await import("../api/authApi");
	const sent = state.token;
	if (!sent) return;
	try {
		const newToken = await refreshToken(sent);
		// Signed out meanwhile, or confirmed who they are: the answer comes too late.
		if (state.token === sent) setSessionToken(newToken, RETRY_MS);
	} catch (error) {
		// What stands in its place has a swap of its own to come.
		if (state.token !== sent) return;
		if (endsSession(error)) {
			dropSessionToken();
		} else {
			if (refreshTimer) clearTimeout(refreshTimer);
			refreshTimer = setTimeout(() => void refreshSession(), RETRY_MS);
		}
	}
}

/** When a token is to be swapped, in seconds since the epoch: 5 minutes before it ends, or a day old. */
function swapAt(token: string): number | null {
	const payload = decodeJwtPayload(token);
	if (!payload?.exp) return null;
	const beforeItEnds = payload.exp - 5 * 60;
	return payload.iat ? Math.min(beforeItEnds, payload.iat + SWAP_AFTER_SECONDS) : beforeItEnds;
}

/**
 * Schedule the swap of a token, at once where its time has come, but not before `atLeast`
 * ms: on a clock days ahead of the API's each new one would be due as it comes.
 */
function scheduleRefresh(token: string, atLeast = 0): void {
	if (refreshTimer) clearTimeout(refreshTimer);

	const refreshAt = swapAt(token);
	if (refreshAt === null) return;
	const delayMs = Math.max(atLeast, (refreshAt - Date.now() / 1000) * 1000);

	refreshTimer = setTimeout(() => void refreshSession(), delayMs);
}

function cancelRefresh(): void {
	if (refreshTimer) {
		clearTimeout(refreshTimer);
		refreshTimer = null;
	}
}

/**
 * On window focus, check whether the token's swap is due.
 * This handles cases where the user was away and the scheduled refresh missed.
 */
if (typeof document !== "undefined") {
	document.addEventListener("visibilitychange", async () => {
		if (document.visibilityState !== "visible") return;
		if (!state.token || !state.isAuthenticated) return;

		const refreshAt = swapAt(state.token);
		if (refreshAt === null || refreshAt > Date.now() / 1000) return;
		await refreshSession();
	});

	// What another tab stored for the same account is this tab's too. Left with the old
	// one, a tab would swap it later and store that, and undo what was chosen since: to
	// stay signed in here, or no longer.
	window.addEventListener("storage", (event) => {
		if (event.key === SESSION_TOKEN_KEY && state.token) replacedToken(state.token);
	});
}

/**
 * Who is signed in, from /me. Asked again until it answers: the session
 * stands meanwhile, without the account's email (the sidebar shows none, and
 * storage scoped by the account — pins, recent projects — reads empty).
 */
async function loadUser(): Promise<void> {
	const sent = state.token;
	if (!sent) return;
	try {
		const { getCurrentUser } = await import("../api/authApi");
		const userInfo = await getCurrentUser();
		setUser({ email: userInfo.email, displayName: userInfo.display_name });
	} catch (error) {
		if (endsSession(error) && state.token === sent) {
			dropSessionToken();
		} else if (state.token) {
			userTimer = setTimeout(() => void loadUser(), RETRY_MS);
		}
	}
}

/**
 * Initialize the auth store from localStorage.
 * If a token exists, fetches user info from the API.
 */
export async function initializeAuth(): Promise<void> {
	const storedToken = localStorage.getItem(SESSION_TOKEN_KEY);
	if (storedToken && !isTokenExpired(storedToken)) {
		state = {
			token: storedToken,
			isAuthenticated: true,
			isLoading: false,
			user: null,
		};
		emitChange();
		scheduleRefresh(storedToken);

		// Fetch user info in the background
		await loadUser();
	} else {
		if (storedToken) localStorage.removeItem(SESSION_TOKEN_KEY);
		state = {
			token: null,
			isAuthenticated: false,
			isLoading: false,
			user: null,
		};
		emitChange();
	}
}

export function setSessionToken(token: string, nextSwapAtLeast = 0): void {
	localStorage.setItem(SESSION_TOKEN_KEY, token);
	state = {
		...state,
		token,
		isAuthenticated: true,
		isLoading: false,
	};
	emitChange();
	scheduleRefresh(token, nextSwapAtLeast);
}

/**
 * What the browser keeps for an account was under its address until 2026-12-16.
 * An address can change, and then everything kept would be lost, so it is under
 * the account's id; what is there from before is moved.
 */
function moveKept(email: string, account: string): void {
	try {
		const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i) ?? "");
		for (const key of keys) {
			if (!key.startsWith("beats") || !key.endsWith(`:${email}`)) continue;
			const moved = key.slice(0, -email.length) + account;
			const kept = localStorage.getItem(key);
			if (kept !== null && localStorage.getItem(moved) === null) localStorage.setItem(moved, kept);
			localStorage.removeItem(key);
		}
	} catch {
		// Nothing is stored here, then.
	}
}

export function setUser(user: UserInfo): void {
	const account = accountIdOf(state.token);
	if (account) moveKept(user.email, account);
	state = { ...state, user };
	emitChange();
}

/**
 * The API refused this tab's token. What another tab has stored since, for whoever
 * signed in there, is not this tab's to take away.
 */
export function dropSessionToken(): void {
	const stored = localStorage.getItem(SESSION_TOKEN_KEY);
	const own = state.token;
	clearSessionToken();
	if (stored !== null && stored !== own) localStorage.setItem(SESSION_TOKEN_KEY, stored);
}

export function clearSessionToken(): void {
	cancelRefresh();
	if (userTimer) {
		clearTimeout(userTimer);
		userTimer = null;
	}
	localStorage.removeItem(SESSION_TOKEN_KEY);
	state = {
		token: null,
		isAuthenticated: false,
		isLoading: false,
		user: null,
	};
	emitChange();
}

/**
 * Whether another token for the same account stands where the API refused this one.
 * Turning the authenticator app on or confirming it's you gives the tab a new one and
 * ends the old, which the other open tabs still hold: they take up the one it stored.
 */
export function replacedToken(refused: string): boolean {
	const stands = (token: string | null) =>
		token !== null &&
		token !== refused &&
		!isTokenExpired(token) &&
		accountIdOf(token) === accountIdOf(refused);
	if (!state.token) return false;
	if (stands(state.token)) return true;
	const stored = localStorage.getItem(SESSION_TOKEN_KEY);
	if (!stored || !stands(stored)) return false;
	setSessionToken(stored);
	return true;
}

/**
 * Take up the session another tab of this browser began while this one was signed out.
 * True where this tab is signed in by now.
 */
export function takeUpSession(): boolean {
	if (getSessionToken()) return true;
	const stored = localStorage.getItem(SESSION_TOKEN_KEY);
	if (!stored || isTokenExpired(stored)) return false;
	setSessionToken(stored);
	void loadUser();
	return true;
}

/** The token as it is held, ended or not. */
export function heldSessionToken(): string | null {
	return state.token;
}

export function getSessionToken(): string | null {
	if (state.token && isTokenExpired(state.token)) {
		clearSessionToken();
		return null;
	}
	return state.token;
}

/** Whether this browser stays signed in for 30 days after each day it is used. */
export function useStaysSignedIn(): boolean {
	const { token } = useAuth();
	return token !== null && decodeJwtPayload(token)?.stay === true;
}

export function isAuthenticated(): boolean {
	return state.isAuthenticated;
}

function subscribe(callback: () => void): () => void {
	listeners.add(callback);
	return () => listeners.delete(callback);
}

function getSnapshot(): AuthState {
	return state;
}

/**
 * The two accessors the app layer hands to `shared/session`, so the lower
 * layers can scope browser storage per account without importing this feature.
 */
export function subscribeToAuth(callback: () => void): () => void {
	return subscribe(callback);
}

export function getAuthUserKey(): string | null {
	// Once /me has answered, by when what was kept under the address has moved.
	return state.user ? accountIdOf(state.token) : null;
}

/**
 * React hook to access auth state.
 * Re-renders when auth state changes.
 */
export function useAuth(): AuthState {
	// The third is for the home page written at build time, where nobody is signed in.
	return useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
}

/** Before the store has looked: whether this browser holds a session, good or not. */
export function holdsSession(): boolean {
	return localStorage.getItem(SESSION_TOKEN_KEY) !== null;
}
