/**
 * API Client
 * Centralized HTTP client with error handling and authentication.
 * Mirrors the backend's exception handling pattern.
 */

import {
	endSession,
	heldAccountId,
	sessionAccountId,
	sessionToken,
	tokenReplaced,
} from "@/shared/session";
import { config } from "../config";
import {
	countPending,
	enqueueMutation,
	type HttpMethod,
	newClientId,
	type PendingMutation,
} from "../lib/mutationQueue";
import { recordSuspension } from "../lib/suspension";

/**
 * One entry in the {@link ApiError.fields} array. Mirrors the API's
 * 422 validation envelope (api/src/beats/api/errors.py:95) so a form
 * can show inline messages without re-parsing the response.
 */
export interface ApiErrorField {
	/** Dot-joined path of the offending field, e.g. "name" or "items.0.qty". */
	path: string;
	/** Human message from pydantic, e.g. "field required". */
	message: string;
	/** Pydantic validation type, e.g. "missing", "string_too_short". */
	type: string;
}

/**
 * API Error class for handling backend errors consistently.
 * Similar to backend's DomainException hierarchy.
 */
export class ApiError extends Error {
	constructor(
		public readonly statusCode: number,
		message: string,
		public readonly code?: string,
		public readonly fields?: ApiErrorField[],
	) {
		super(message);
		this.name = "ApiError";
	}

	/**
	 * Check if error is a specific type based on status code
	 */
	isNotFound(): boolean {
		return this.statusCode === 404;
	}

	isUnauthorized(): boolean {
		return this.statusCode === 401;
	}

	isConflict(): boolean {
		return this.statusCode === 409;
	}

	isBadRequest(): boolean {
		return this.statusCode === 400;
	}

	isValidationError(): boolean {
		return this.statusCode === 422;
	}
}

/**
 * Surface an API error's human message, falling back to a caller-
 * supplied generic when the error wasn't an Error or carried no
 * message. Use this in `onError` handlers so toasts read like
 * "Project archived [PROJECT_ARCHIVED]" instead of the generic
 * "Failed to save"; an ApiError's `message` already includes the
 * envelope's detail + code + (for 422) fields[] suffix.
 *
 * Pass a fallback that makes sense without context — it's what the
 * user sees when something exotic blew up (a thrown string, etc.).
 *
 * A request that got no answer has only the browser's own words
 * ("Failed to fetch"), so that is said in ours.
 */
export function describeError(err: unknown, fallback: string): string {
	if (!(err instanceof ApiError) && isNetworkError(err)) {
		return "Can't reach the server. Check your connection and try again.";
	}
	if (err instanceof Error && err.message) {
		return err.message;
	}
	return fallback;
}

/**
 * The per-field messages of a 422, keyed by their dot-joined path
 * ("contract.terms.0.percentage"), so a form can pin each one next to
 * the right input. Empty for anything that is not an ApiError with
 * `fields`; a path the API reports twice keeps its first message.
 */
export function apiFieldErrors(err: unknown): Record<string, string> {
	const out: Record<string, string> = {};
	if (!(err instanceof ApiError) || !err.fields) return out;
	for (const f of err.fields) {
		const path = (f.path ?? "").trim();
		const message = (f.message ?? "").trim();
		if (!message || out[path] !== undefined) continue;
		out[path] = message;
	}
	return out;
}

/**
 * Render a 422-style fields array as a human suffix appended to the
 * envelope's `detail`. Skips empty paths/messages defensively so a
 * malformed entry doesn't produce "name (), email ()" garbage.
 */
function appendFieldDetails(detail: string, fields: ApiErrorField[]): string {
	const parts: string[] = [];
	for (const f of fields) {
		const path = (f.path ?? "").trim();
		const message = (f.message ?? "").trim();
		if (!path && !message) continue;
		if (path && message) parts.push(`${path} (${message})`);
		else parts.push(path || message);
	}
	return parts.length === 0 ? detail : `${detail}: ${parts.join(", ")}`;
}

/**
 * Get headers for authenticated JSON requests.
 * Uses JWT Bearer token from WebAuthn session.
 */
function getAuthHeaders(): Record<string, string> {
	const token = sessionToken();

	if (token) {
		return {
			"Content-Type": "application/json",
			Authorization: `Bearer ${token}`,
		};
	}

	return {
		"Content-Type": "application/json",
	};
}

/**
 * Get headers for read-only requests (auth required for all endpoints)
 */
function getReadHeaders(): Record<string, string> {
	const token = sessionToken();
	const headers: Record<string, string> = { Accept: "application/json" };

	if (token) {
		headers.Authorization = `Bearer ${token}`;
	}

	return headers;
}

/** The call whose answer holds this browser's next token, while there is one (`postForToken`). */
let swap: Promise<unknown> | null = null;

/**
 * Whether a token that the API refused was only an old one, with another in its place.
 * A call that brings the next one ends the old before it answers, so that is waited
 * for; `waits` is false for that call itself.
 */
async function isOld(refused: string | null, waits: boolean): Promise<boolean> {
	if (!refused) return false;
	if (waits) await swap;
	return tokenReplaced(refused);
}

/**
 * How many stops are on their way that are kept should the session have ended
 * (`outlivesSession`). Pressing Stop makes the page ask for other things too, and the
 * first 401 among those would load the page anew and the stop be lost with it.
 */
let stopsOnTheWay = 0;

/**
 * The ApiError a non-ok response stands for, read off the envelope
 * (`{detail, code, fields?}`). A 401 also ends the session and sends the
 * browser to sign in, whoever made the call: an expired token is the same on
 * every route, but not where it has been replaced since it was `sent`. A call
 * sent with none has no session to end, and its caller says what was wrong. A 403
 * ACCOUNT_SUSPENDED instead shows the suspension notice (shared/lib/suspension.ts):
 * the session ends there too, but the person is told why rather than finding
 * themselves signed out into a loop.
 *
 * The page is not loaded anew while a stop is on its way: ending the session leads the
 * app to sign in too, and cuts nothing off.
 */
export async function apiErrorFrom(
	response: Response,
	sent: string | null = null,
	waits = true,
): Promise<ApiError> {
	const errorBody = await response.json().catch(() => ({}));

	if (response.status === 401 && sent !== null && !(await isOld(sent, waits))) {
		endSession();
		// Not from the page itself, where that would take what it says away.
		if (stopsOnTheWay === 0 && window.location.pathname !== "/sign-in") {
			window.location.replace("/sign-in");
		}
	}
	if (response.status === 403 && errorBody.code === "ACCOUNT_SUSPENDED") {
		recordSuspension(
			typeof errorBody.detail === "string" && errorBody.detail !== ""
				? errorBody.detail
				: "This account is suspended.",
		);
	}
	const fields = Array.isArray(errorBody.fields)
		? (errorBody.fields as ApiErrorField[])
		: undefined;
	const baseMessage =
		errorBody.detail || errorBody.message || `Request failed: ${response.statusText}`;
	// Append the per-field messages to the human message so any
	// caller that just renders err.message gets useful detail —
	// "Validation failed for 2 fields: name (field required), email
	// (invalid format)". Forms that need structured access still
	// have err.fields untouched.
	const message =
		fields && fields.length > 0 ? appendFieldDetails(baseMessage, fields) : baseMessage;
	return new ApiError(response.status, message, errorBody.code, fields);
}

export async function apiClient<T>(
	endpoint: string,
	options?: RequestInit,
	waits = true,
): Promise<T> {
	const isWrite = options?.method && options.method !== "GET";
	const send = async () => {
		const sent = sessionToken();
		const response = await fetch(`${config.apiBaseUrl}${endpoint}`, {
			...options,
			headers: {
				...(isWrite ? getAuthHeaders() : getReadHeaders()),
				...options?.headers,
			},
		});
		return { sent, response };
	};

	let { sent, response } = await send();
	// Refused before it was looked at, so that a write goes again as well as a read.
	if (response.status === 401 && (await isOld(sent, waits))) ({ sent, response } = await send());

	if (!response.ok) {
		throw await apiErrorFrom(response, sent, waits);
	}

	// Handle empty responses (204 No Content)
	if (response.status === 204) {
		return undefined as T;
	}

	return response.json();
}

/**
 * `headers` is for a route whose secret goes in one rather than in the URL,
 * which Cloud Run's request log keeps for 30 days (#376) — the invite token
 * the join routes take. It merges after the session's, so it can add to
 * them but a caller passing `Authorization` replaces it on purpose.
 */
export function get<T>(endpoint: string, headers?: Record<string, string>): Promise<T> {
	return apiClient<T>(endpoint, { method: "GET", headers });
}

export function post<T>(
	endpoint: string,
	body?: unknown,
	headers?: Record<string, string>,
): Promise<T> {
	return apiClient<T>(endpoint, {
		method: "POST",
		body: body ? JSON.stringify(body) : undefined,
		headers,
	});
}

/**
 * A POST whose answer takes the place of the token it was sent with, which the API
 * refuses from some time before it answers. `take` signs in with the new one, and
 * whatever else was refused meanwhile waits for that.
 */
export async function postForToken<T>(
	endpoint: string,
	body: unknown,
	take: (answer: T) => void,
): Promise<T> {
	const options = { method: "POST", body: JSON.stringify(body) };
	const call = apiClient<T>(endpoint, options, false).then((answer) => {
		take(answer);
		return answer;
	});
	const settled = call.catch(() => {});
	swap = settled;
	try {
		return await call;
	} finally {
		if (swap === settled) swap = null;
	}
}

export function put<T>(endpoint: string, body: unknown): Promise<T> {
	return apiClient<T>(endpoint, {
		method: "PUT",
		body: JSON.stringify(body),
	});
}

export function patch<T>(endpoint: string, body: unknown): Promise<T> {
	return apiClient<T>(endpoint, {
		method: "PATCH",
		body: JSON.stringify(body),
	});
}

export function del<T>(endpoint: string): Promise<T> {
	return apiClient<T>(endpoint, { method: "DELETE" });
}

/**
 * A GET that never carries the session.
 *
 * The one public route the SPA reads is a report link (`/api/reports`,
 * docs/billing.md phase 1c). Its token is the whole of the authorisation,
 * and the page has to work for a client who has no account at all.
 * Attaching the owner's bearer token when they happen to be signed in would
 * make the page behave differently for them than for the person they sent
 * it to, which is the one thing a "see what your client sees" page must not
 * do.
 *
 * Not `get` with headers overridden: `apiClient` spreads its own headers
 * first, so an override can replace `Authorization` but never remove it.
 *
 * `headers` is for a route whose secret goes in one rather than in the URL,
 * which Cloud Run's request log keeps for 30 days (#376).
 */
export async function getPublic<T>(
	endpoint: string,
	headers: Record<string, string> = {},
): Promise<T> {
	const response = await fetch(`${config.apiBaseUrl}${endpoint}`, {
		method: "GET",
		headers: { Accept: "application/json", ...headers },
	});

	if (!response.ok) {
		throw await apiErrorFrom(response);
	}

	return response.json();
}

// Offline-aware mutation wrapper (Stage 1.4)

/**
 * Signals a network-layer failure so callers can branch on "queue vs throw".
 * Does not wrap 4xx/5xx responses — those indicate the request reached the
 * server, and queueing them would compound user-facing errors.
 */
function isNetworkError(err: unknown): boolean {
	if (err instanceof TypeError) return true; // fetch throws TypeError on network failure
	if (err instanceof DOMException && err.name === "TimeoutError") return true; // WRITE_TIMEOUT_MS
	if (typeof navigator !== "undefined" && navigator.onLine === false) return true;
	return false;
}

/**
 * How long a write may go without an answer. On a connection that is up and leads nowhere a
 * request can hang for minutes, and whatever is done meanwhile waits behind it. Given up on, it
 * is queued under the same client id, so one that did arrive is not done twice.
 */
const WRITE_TIMEOUT_MS = 20_000;

export interface MutateOptions {
	/** Attach an X-Client-Id for server-side idempotency. Defaults to true. */
	idempotent?: boolean;
	/** Override the auto-generated client id (useful for retries). */
	clientId?: string;
	/** Opt out of queuing on network failure. Defaults to true. */
	queueOnFailure?: boolean;
	/** The write before this one, which it is sent after. Never rejects. */
	after?: Promise<unknown>;
}

export interface MutateResult<T> {
	status: "sent" | "queued";
	data?: T;
	clientId: string;
	queueError?: string;
	/** Queued because the session had ended: it is sent once the person has signed in again. */
	signedOut?: boolean;
}

/**
 * Whether a write is kept when the session it was made in has ended. Only a stop, which
 * names the timer it is for (`expected`) and so can end no other, however late it is sent.
 * A start or a switch sent days later would open a timer that has run since then.
 */
function outlivesSession(method: HttpMethod, path: string, body: unknown): boolean {
	return (
		method === "POST" &&
		path === "/api/projects/stop" &&
		!!(body as { expected?: unknown } | undefined)?.expected
	);
}

/**
 * Perform a mutation with offline queueing + idempotency.
 *
 * - Attaches `X-Client-Id` so the server can de-dupe replays.
 * - **Goes straight out only when nothing is waiting ahead of it.** With a
 *   queue behind it, a write sent now lands before writes made earlier — a
 *   new start before a queued stop, an edit before the create it edits — and
 *   the API sees the day in an order nobody made it in. So it joins the back
 *   of the queue instead and the sync engine, which replays in order one at a
 *   time, sends it in its turn. This is the companion's rule 6
 *   (docs/companion-offline.md), which the web was missing (#376).
 * - On a TypeError (network failure) or navigator.onLine === false, writes the
 *   mutation to IndexedDB and returns `{status: "queued"}`. The sync engine
 *   drains the queue on reconnect.
 * - HTTP errors (4xx/5xx) propagate as `ApiError` and are NOT queued, but for a stop
 *   refused because the session had ended (`outlivesSession`).
 */
export async function apiMutate<T>(
	method: HttpMethod,
	path: string,
	body: unknown,
	options: MutateOptions = {},
): Promise<MutateResult<T>> {
	// Every queued write is stamped with the account it was made under, read
	// synchronously off the token's `sub`, and replays only under that
	// account (drainPending): the IndexedDB queue is the browser's, not the
	// account's, and an unstamped write would replay under whoever signs in
	// next on this machine. Read before anything is waited for, and before
	// `sessionToken`, which lets go of a session that has ended: the page asks
	// for that as it draws, and the account goes with it.
	const accountId = heldAccountId() ?? undefined;
	const kept =
		options.queueOnFailure !== false &&
		accountId !== undefined &&
		outlivesSession(method, path, body);
	if (!kept) return sendOrQueue(method, path, body, options, accountId, false);
	stopsOnTheWay += 1;
	try {
		return await sendOrQueue(method, path, body, options, accountId, true);
	} finally {
		stopsOnTheWay -= 1;
	}
}

/** `kept` is for a write that waits for the person to sign in again, had the session ended. */
async function sendOrQueue<T>(
	method: HttpMethod,
	path: string,
	body: unknown,
	options: MutateOptions,
	accountId: string | undefined,
	kept: boolean,
): Promise<MutateResult<T>> {
	const { idempotent = true, queueOnFailure = true } = options;
	const clientId = options.clientId ?? newClientId();

	const headers: Record<string, string> = {};
	if (idempotent) headers["X-Client-Id"] = clientId;

	await options.after;

	// Whoever may have signed in meanwhile is not who made the write.
	const hasEnded = () => accountId !== undefined && sessionAccountId() !== accountId;

	// Queued behind earlier writes, not raced past them. Only for a caller
	// that would have queued on failure anyway: `queueOnFailure: false` asks
	// for the answer now and gets to keep asking. Once the session has ended,
	// a kept write waits and any other is sent, for the API to say so.
	if (queueOnFailure && (hasEnded() ? kept : (await countPending(accountId)) > 0)) {
		try {
			await enqueueMutation({ method, path, body, clientId, accountId });
			return { status: "queued", clientId, signedOut: kept && hasEnded() };
		} catch {
			// The queue could not take it. Sending is then better than
			// losing it, even out of order.
		}
	}

	try {
		const data = await apiClient<T>(path, {
			method,
			body: body === undefined ? undefined : JSON.stringify(body),
			headers,
			signal: AbortSignal.timeout(WRITE_TIMEOUT_MS),
		});
		return { status: "sent", data, clientId };
	} catch (err) {
		const signedOut = kept && (hasEnded() || (err instanceof ApiError && err.isUnauthorized()));
		if (queueOnFailure && (signedOut || isNetworkError(err))) {
			try {
				const pending: Omit<PendingMutation, "id" | "enqueuedAt" | "attempts"> = {
					method,
					path,
					body,
					clientId,
					accountId,
				};
				await enqueueMutation(pending);
				return { status: "queued", clientId, signedOut };
			} catch (queueErr) {
				// Not kept after all, so not promised either.
				if (signedOut) throw err;
				const message = queueErr instanceof Error ? queueErr.message : String(queueErr);
				return { status: "queued", clientId, queueError: message };
			}
		}
		throw err;
	}
}

/**
 * Replay a queued mutation exactly once. Used by the sync engine.
 * Does not re-queue on failure — the engine decides whether to retry.
 */
export async function replayMutation(pending: PendingMutation): Promise<void> {
	await apiClient(pending.path, {
		method: pending.method,
		body: pending.body === undefined ? undefined : JSON.stringify(pending.body),
		headers: { "X-Client-Id": pending.clientId },
		signal: AbortSignal.timeout(WRITE_TIMEOUT_MS),
	});
}
