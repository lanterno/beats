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
	/** True when a sign-in through a provider created this account. */
	sso_provisioned: boolean;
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
	/** False once its provider is no longer offered; an older API leaves it out. */
	signs_in?: boolean;
}

/** Whether it is a way into the account, which is what the API lets a last passkey go by. */
export const signsIn = (identity: LinkedIdentity) => identity.signs_in !== false;

export interface SSOStart {
	/** Where to send the browser. */
	authorize_url: string;
	/** Comes back on the callback; kept to check the callback is ours. */
	state: string;
}

export interface SSOComplete {
	intent: "sign_in" | "link";
	provider: string;
	/** A session token, for a sign-in; null for a link. */
	token: string | null;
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

export function registerStart(email: string, displayName?: string): Promise<RegisterStartResponse> {
	return authPost("/register/start", { email, display_name: displayName });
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

/** Detach the identity linked through a provider. */
export async function unlinkSsoIdentity(providerId: string): Promise<UserInfo> {
	const { del } = await import("@/shared/api");
	return del<UserInfo>(`/api/account/sso/${encodeURIComponent(providerId)}`);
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

/**
 * Show again, with one of the account's own passkeys, that the person at the
 * keyboard holds the account: what a route answering 403 REAUTH_REQUIRED asks
 * for (docs/account-controls.md § Fresh sign-in). The API answers a token for the
 * same sign-in, signed in now, and revokes the one presented, so the new one
 * replaces it here as a refresh's does.
 *
 * An account that signs in only through single sign-on has no passkey to ask:
 * the options answer 409 NO_PASSKEY, and that person signs in again through
 * their provider instead. A passkey that fails is 400 REAUTH_FAILED, never a
 * 401, so the session in hand survives it.
 */
export async function reauthenticate(): Promise<void> {
	const [{ startAuthentication }, { post }] = await Promise.all([
		import("@simplewebauthn/browser"),
		import("@/shared/api"),
	]);
	const { options } = await post<LoginOptions>("/api/account/reauth/options");
	const credential = await startAuthentication({ optionsJSON: options });
	const { token } = await post<VerifyResponse>("/api/account/reauth/verify", { credential });
	setSessionToken(token);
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

export async function deleteCredential(credentialId: string): Promise<void> {
	const { del } = await import("@/shared/api");
	await del(`/api/account/credentials/${encodeURIComponent(credentialId)}`);
}

export async function getCurrentUser(): Promise<UserInfo> {
	const { get } = await import("@/shared/api");
	return get<UserInfo>("/api/account/me");
}
