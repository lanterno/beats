/**
 * Auth API Client
 * Handles WebAuthn registration and authentication API calls.
 */
import type {
	PublicKeyCredentialCreationOptionsJSON,
	PublicKeyCredentialRequestOptionsJSON,
} from "@simplewebauthn/browser";
import { ApiError } from "@/shared/api";
import { config } from "@/shared/config";
import { deviceName } from "../lib/deviceName";
import { clearSessionToken, getSessionToken, setSessionToken } from "../stores/authStore";

export interface RegisterStartResponse {
	options: PublicKeyCredentialCreationOptionsJSON;
	user_id: string;
}

/** A code went to the address, and nothing more is done until it is typed in. */
export interface CodeSent {
	/** What the code is checked against, and the sign-up goes on with. */
	ticket: string;
	resend_in_seconds: number;
}

export interface LoginOptions {
	options: PublicKeyCredentialRequestOptionsJSON;
}

export interface VerifyResponse {
	verified: boolean;
	token: string;
}

export interface UserInfo {
	email: string;
	display_name: string | null;
	identities: LinkedIdentity[];
	/** Every passkey and linked identity, the oldest first. */
	ways_in: WayIn[];
	/** True when a sign-in through a provider created this account. */
	sso_provisioned: boolean;
	/** Whether an address can be confirmed here. An API from before 2026-12-16 doesn't say. */
	sends_mail?: boolean;
	/** The main one first. Nor does that API list them. */
	addresses?: AddressInfo[];
}

/** An address on the account. One never confirmed is there as the main one alone. */
export interface AddressInfo {
	address: string;
	main: boolean;
	/** When the person showed that they read its mail. */
	proved_at: string | null;
	signs_in_since: string | null;
}

/**
 * A passkey or a linked identity, and what may be done about it: the API's
 * reading, which nothing here works out again (docs/account-controls.md § The
 * ways into an account).
 */
export interface WayIn {
	kind: "passkey" | "provider";
	/** The passkey's id, or the provider's. */
	id: string;
	/** What the passkey is called, or the address or name at the provider. */
	name: string | null;
	/** A linked identity's: what its provider is called. */
	provider_name: string | null;
	added_at: string;
	signs_in: boolean;
	/** Whether the person can show it's them with it. */
	confirms: boolean;
	/** Nothing else would be left without it, so it stays. */
	only: boolean;
	/** What the account has to remove it with at once: the others take seven days. */
	goes_now_with: Pick<WayIn, "kind" | "id">[];
	/** When it goes, if that has been asked for. */
	goes_at: string | null;
}

export interface WayInAct {
	act: "remove" | "keep";
	kind: WayIn["kind"];
	id: string;
}

/** What came of one: `goes_at` is for a removal that waits. */
export interface WayInActed {
	act: WayInAct;
	goes_at: string | null;
}

// Single sign-on (OpenID Connect)

export interface SSOProvider {
	id: string;
	name: string;
}

/** An identity at a provider that signs into this account. */
export interface LinkedIdentity {
	provider: string;
	/** The provider's name, or its id once the instance no longer offers it. */
	provider_name: string;
	name: string | null;
	email: string | null;
	linked_at: string;
}

export interface SSOStart {
	/** Where to send the browser. */
	authorize_url: string;
	/** Comes back on the callback; kept to check the callback is ours. */
	state: string;
}

export interface SSOComplete {
	intent: "sign_in" | "link" | "confirm";
	provider: string;
	/** A session token, for a sign-in and for one a confirmation renewed. */
	token: string | null;
	/** What was done, where the confirmation was for something. */
	done?: WayInActed | null;
	created: boolean;
}

const AUTH_BASE = `${config.apiBaseUrl}/api/auth`;

/** What the API said no with, for a caller that has to tell it from no answer. */
async function refusal(response: Response, path: string): Promise<ApiError> {
	const error = await response.json().catch(() => ({}));
	return new ApiError(response.status, error.detail || `Request to ${path} failed`, error.code);
}

async function authPost<T>(path: string, body?: unknown): Promise<T> {
	const init: RequestInit = { method: "POST", headers: { "Content-Type": "application/json" } };
	if (body !== undefined) init.body = JSON.stringify(body);
	const response = await fetch(`${AUTH_BASE}${path}`, init);
	if (!response.ok) throw await refusal(response, path);
	return response.json();
}

async function authGet<T>(path: string): Promise<T> {
	const response = await fetch(`${AUTH_BASE}${path}`);
	if (!response.ok) throw await refusal(response, path);
	return response.json();
}

/**
 * Begin a sign-up: the passkey's options at once where no mail is sent, else a
 * code to the address first. `can_confirm` says this app asks for that code.
 */
export function registerStart(
	email: string,
	displayName?: string,
): Promise<RegisterStartResponse | CodeSent> {
	return authPost("/register/start", { email, display_name: displayName, can_confirm: true });
}

/** The code, which the passkey's options come after. A wrong one costs one of five tries. */
export function confirmSignUp(ticket: string, code: string): Promise<{ confirmed: boolean }> {
	return authPost("/register/code", { ticket, code });
}

/**
 * The passkey's options once the code was right, for right before the device is
 * asked and for one passkey alone. They are all for one account, so the device
 * puts a new passkey in the place of the last, and once the account is there the
 * API refuses, which keeps the one it has on the device.
 */
export function signUpOptions(ticket: string): Promise<RegisterStartResponse> {
	return authPost("/register/options", { ticket });
}

export function verifyRegistration(
	credential: unknown,
	deviceName?: string,
): Promise<VerifyResponse> {
	return authPost("/register/verify", { credential, device_name: deviceName });
}

export function getLoginOptions(): Promise<LoginOptions> {
	return authGet("/login/options");
}

export function verifyLogin(credential: unknown): Promise<VerifyResponse> {
	return authPost("/login/verify", { credential });
}

// Single sign-on (OpenID Connect)
//
// The API keeps each sign-in's secrets; the browser keeps only its `state`,
// in sessionStorage, to check that a callback it receives is one this tab
// started. A link started from Settings goes the same way and is finished
// with the same session.

const SSO_STATE_KEY = "beats.sso.state";

/** The providers this instance offers. Never throws: none is an empty list. */
export async function getSsoProviders(): Promise<SSOProvider[]> {
	try {
		const response = await fetch(`${AUTH_BASE}/sso/providers`);
		if (!response.ok) return [];
		return (await response.json()).providers;
	} catch {
		return [];
	}
}

function goToProvider(started: SSOStart): void {
	sessionStorage.setItem(SSO_STATE_KEY, started.state);
	window.location.assign(started.authorize_url);
}

/** Leave for the provider's sign-in page. */
export async function startSsoSignIn(providerId: string): Promise<void> {
	const { post } = await import("@/shared/api");
	goToProvider(await post<SSOStart>(`/api/auth/sso/${encodeURIComponent(providerId)}/start`));
}

/** Leave for the provider to link an identity to the signed-in account. */
export async function startSsoLink(providerId: string): Promise<void> {
	const { post } = await import("@/shared/api");
	goToProvider(await post<SSOStart>(`/api/account/sso/${encodeURIComponent(providerId)}/link`));
}

/**
 * Leave for the provider to show it's the person: for `act`, which the API does
 * as they come back, or else to renew the sign-in.
 */
export async function startSsoConfirm(providerId: string, act?: WayInAct): Promise<void> {
	const { post } = await import("@/shared/api");
	goToProvider(
		await post<SSOStart>(`/api/account/reauth/provider/${encodeURIComponent(providerId)}`, {
			act: act ?? null,
		}),
	);
}

/**
 * Whether `state` is the one this tab sent. Read once: the stored value is
 * removed either way, so a callback can't be replayed into this check.
 */
export function takeSsoState(state: string): boolean {
	const expected = sessionStorage.getItem(SSO_STATE_KEY);
	sessionStorage.removeItem(SSO_STATE_KEY);
	return expected !== null && expected === state;
}

/** Hand the provider's code to the API; sent with the session, if there is one. */
export async function completeSso(code: string, state: string): Promise<SSOComplete> {
	const { post } = await import("@/shared/api");
	return post<SSOComplete>("/api/auth/sso/complete", { code, state });
}

export async function logout(): Promise<void> {
	const { post } = await import("@/shared/api");
	await post("/api/account/logout");
}

/**
 * A fresh token for the session, or null when there is no session left to
 * refresh. A failure is thrown, not swallowed: a 401 ends the session and a
 * network error or a 5xx does not (`endsSession` in the auth store).
 */
export async function refreshToken(): Promise<string | null> {
	const token = getSessionToken();
	if (!token) return null;
	const { post } = await import("@/shared/api");
	const data = await post<{ token: string }>("/api/account/refresh");
	return data.token;
}

/** One of the account's own passkeys, asked to sign. */
async function askPasskey(): Promise<unknown> {
	const [{ startAuthentication }, { post }] = await Promise.all([
		import("@simplewebauthn/browser"),
		import("@/shared/api"),
	]);
	const { options } = await post<LoginOptions>("/api/account/reauth/options");
	return startAuthentication({ optionsJSON: options });
}

/**
 * Show again, with a passkey, that the person at the keyboard holds the
 * account: what a route answering 403 REAUTH_REQUIRED asks for
 * (docs/account-controls.md § Fresh sign-in). The API answers a token for the
 * same sign-in, signed in now, and revokes the one presented, so the new one
 * replaces it here as a refresh's does. A passkey that fails is 400
 * REAUTH_FAILED, never a 401, so the session in hand survives it.
 */
export async function reauthenticate(): Promise<void> {
	const credential = await askPasskey();
	const { post } = await import("@/shared/api");
	const { token } = await post<VerifyResponse>("/api/account/reauth/verify", { credential });
	setSessionToken(token);
}

/** Remove a way in, or keep one that is to go, signed for with a passkey. */
export async function actOnWayIn(act: WayInAct): Promise<WayInActed> {
	const credential = await askPasskey();
	const { post } = await import("@/shared/api");
	return post<WayInActed>("/api/account/ways-in", { ...act, credential });
}

/**
 * End every sign-in of this account, this one included, and revoke its
 * assistant tokens unless `keepAssistants` (docs/account-controls.md). Paired
 * devices stay paired. The API has already ended this session when it answers,
 * so there is no logout to send: the local state goes, and the caller leaves.
 * Answers how many assistant tokens were revoked.
 */
export async function signOutEverywhere(keepAssistants: boolean): Promise<number> {
	const { post } = await import("@/shared/api");
	const { assistant_tokens_revoked } = await post<{ assistant_tokens_revoked: number }>(
		"/api/account/sign-out-everywhere",
		{ keep_assistants: keepAssistants },
	);
	clearSessionToken();
	return assistant_tokens_revoked;
}

// Credential Management (authed endpoints — use centralized client)

export interface CredentialInfo {
	id: string;
	device_name: string | null;
	created_at: string;
}

/** `token` is for an account just made, before it is the one signed in. */
export async function listCredentials(token?: string): Promise<CredentialInfo[]> {
	const { get } = await import("@/shared/api");
	return get<CredentialInfo[]>(
		"/api/account/credentials",
		token ? { Authorization: `Bearer ${token}` } : undefined,
	);
}

/**
 * Put another passkey on this account, for this device.
 *
 * Not `/api/auth/register/*`: that is the sign-up door, and it answers 409
 * for an email that already has a passkey. So until #376 an account could
 * hold exactly one — no second device, and losing it locked the account out
 * unless single sign-on was linked. These two calls run the same ceremony
 * behind the session, so the account is the token's and no new token comes
 * back; the one in hand keeps working.
 *
 * The browser refuses to enrol an authenticator this account already holds
 * (the options' `excludeCredentials`), which surfaces as `InvalidStateError`
 * — a passkey already on this device, not a failure.
 *
 * Answers the new passkey's id, for `rememberOwnPasskey`.
 */
export async function addPasskey(): Promise<string> {
	const [{ startRegistration }, { post }] = await Promise.all([
		import("@simplewebauthn/browser"),
		import("@/shared/api"),
	]);
	const { options } = await post<{ options: PublicKeyCredentialCreationOptionsJSON }>(
		"/api/account/credentials/start",
	);
	const credential = await startRegistration({ optionsJSON: options });
	await post("/api/account/credentials/verify", {
		credential,
		device_name: deviceName(),
	});
	return credential.id;
}

/** `token` is for an account just made, before it is the one signed in. */
export async function getCurrentUser(token?: string): Promise<UserInfo> {
	const { get } = await import("@/shared/api");
	return get<UserInfo>("/api/account/me", token ? { Authorization: `Bearer ${token}` } : undefined);
}

// The addresses on the account (docs/account-controls.md § Addresses). Each but the
// code itself takes a recent sign-in.

/** Mail a code to an address, to add it or to confirm the main one. */
export async function sendAddressCode(address: string): Promise<CodeSent> {
	const { post } = await import("@/shared/api");
	return post<CodeSent>("/api/account/addresses/code", { address });
}

/** The code, which a right answer spends. */
export async function proveAddress(
	ticket: string,
	code: string,
): Promise<{ address: string; proved_at: string }> {
	const { post } = await import("@/shared/api");
	return post("/api/account/addresses/prove", { ticket, code });
}

/** Make a confirmed address the main one, and have the person's passkeys say so. */
export async function makeAddressMain(address: string): Promise<string> {
	const { post } = await import("@/shared/api");
	const main = await post<{
		email: string;
		rp_id: string;
		user_handle: string;
		display_name: string;
	}>("/api/account/addresses/main", { address });
	tellPasskeys({
		rpId: main.rp_id,
		userId: main.user_handle,
		name: main.email,
		displayName: main.display_name,
	});
	return main.email;
}

export async function removeAddress(address: string): Promise<void> {
	const { post } = await import("@/shared/api");
	await post("/api/account/addresses/remove", { address });
}

/**
 * A passkey shows the address it was made with. Not every browser can be told of
 * another, nor every keeper of passkeys changes it, and nothing rests on it.
 */
function tellPasskeys(details: {
	rpId: string;
	userId: string;
	name: string;
	displayName: string;
}): void {
	const keeper = window.PublicKeyCredential as
		| { signalCurrentUserDetails?: (told: typeof details) => Promise<void> }
		| undefined;
	try {
		keeper?.signalCurrentUserDetails?.(details)?.catch(() => {});
	} catch {
		// It can be there and refuse.
	}
}
