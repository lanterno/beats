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
import { clearSessionToken, setSessionToken } from "../stores/authStore";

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
	/** Every passkey, linked identity and address that signs in, the oldest first. */
	ways_in: WayIn[];
	/** True when a sign-in through a provider created this account. */
	sso_provisioned: boolean;
	/** Whether an address can be confirmed here. An API from before 2026-12-16 doesn't say. */
	sends_mail?: boolean;
	/** The main one first. Nor does that API list them. */
	addresses?: AddressInfo[];
	/** The authenticator app. An API from before there was one doesn't say. */
	second_factor?: SecondFactorInfo;
}

/** The authenticator app (docs/account-controls.md § The authenticator app). */
export interface SecondFactorInfo {
	/** Whether it can be turned on here, by this account. */
	offered: boolean;
	on_since: string | null;
	/** When it goes off, if that has been asked for. */
	goes_at: string | null;
	/** The ids of the ways in that turn it off at once: with the others it takes seven days. */
	goes_now_with: string[];
	recovery_codes_left: number;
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
 * A passkey, a linked identity or an address, and what may be done about it: the API's
 * reading, which nothing here works out again (docs/account-controls.md § The
 * ways into an account).
 */
export interface WayIn {
	kind: "passkey" | "provider" | "address";
	/** The passkey's id, the provider's, or the address. */
	id: string;
	/** What the passkey is called, the address or name at the provider, or the address. */
	name: string | null;
	/** A linked identity's: what its provider is called. */
	provider_name: string | null;
	/** For an address, since when it signs in (`AddressInfo.signs_in_since`). */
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
	/** The authenticator app is no way in, and is turned off and kept as one. */
	kind: WayIn["kind"] | "second_factor";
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
	/** For a sign-in to an account with an authenticator app, in place of the token. */
	second_factor?: SecondStepNeeded | null;
	/** For a sign-in by somebody no account knows. An API from before it was asked doesn't say. */
	first_time?: FirstSignIn | null;
}

/** Who came through a provider, and what making them an account would take. */
export interface FirstSignIn {
	/** Goes back with the answer. */
	ticket: string;
	provider_name: string;
	/** As the provider gives them: anybody may have typed either, unless `email_verified`. */
	name: string | null;
	email: string | null;
	email_verified: boolean;
	/** Whether an employer or a school runs their account there. */
	managed: boolean;
	/** The new account's: none is asked for, the provider's is kept, or a code confirms one. */
	address: "none" | "kept" | "code";
	/** Why no account can be made now. Linking to one they have works all the same. */
	closed: "paused" | "provider" | null;
}

/** What a sign-in still needs: a code from the authenticator app. */
export interface SecondStepNeeded {
	/** Goes back with the code. */
	ticket: string;
	/** Whether the way in they came by turns the app off at once. */
	goes_now: boolean;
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

/** The providers this instance offers, if any. */
export async function getSsoProviders(): Promise<SSOProvider[]> {
	return (await authGet<{ providers: SSOProvider[] }>("/sso/providers")).providers;
}

function goToProvider(started: SSOStart): void {
	sessionStorage.setItem(SSO_STATE_KEY, started.state);
	window.location.assign(started.authorize_url);
}

/** This app has a callback named for each provider (`/auth/callback/google`). */
const OWN_CALLBACK = { own_callback: true };

/** Leave for the provider's sign-in page. */
export async function startSsoSignIn(providerId: string): Promise<void> {
	goToProvider(await authPost(`/sso/${encodeURIComponent(providerId)}/start`, OWN_CALLBACK));
}

/** Leave for the provider to link an identity to the signed-in account. */
export async function startSsoLink(providerId: string): Promise<void> {
	const { post } = await import("@/shared/api");
	const path = `/api/account/sso/${encodeURIComponent(providerId)}/link`;
	goToProvider(await post<SSOStart>(path, OWN_CALLBACK));
}

/**
 * Leave for the provider to show it's the person: for `act`, which the API does
 * as they come back, or else to renew the sign-in.
 */
export async function startSsoConfirm(providerId: string, act?: WayInAct): Promise<void> {
	const { post } = await import("@/shared/api");
	goToProvider(
		await post<SSOStart>(`/api/account/reauth/provider/${encodeURIComponent(providerId)}`, {
			...OWN_CALLBACK,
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

/** Who sent the browser back, as the address says, for the API to hold against whom it sent it to. */
export interface CameBack {
	/** The provider the callback is named for. Null on the one they share. */
	provider: string | null;
	iss: string | null;
}

/**
 * Hand the provider's code to the API; sent with the session, if there is one.
 * `can_second_factor` says this app asks for the code of an authenticator app, and
 * `can_ask` that it asks somebody new what they want (`FirstSignIn`).
 */
export async function completeSso(
	code: string,
	state: string,
	cameBack: CameBack,
): Promise<SSOComplete> {
	const { post } = await import("@/shared/api");
	return post<SSOComplete>("/api/auth/sso/complete", {
		code,
		state,
		came_back: cameBack,
		can_second_factor: true,
		can_ask: true,
	});
}

// Somebody a provider vouched for and no account knows: the ticket is what it goes by.

/** Mail a code to the address a new account is to have. */
export function sendFirstSignInCode(ticket: string, address: string): Promise<CodeSent> {
	return authPost("/sso/create/code", { ticket, address });
}

/** Make the account, with the code where its address takes one, and answer its session. */
export async function createAccount(answer: {
	ticket: string;
	code_ticket?: string;
	code?: string;
}): Promise<string> {
	return (await authPost<{ token: string }>("/sso/create", answer)).token;
}

/** Link it to the account signed in to since. Asked again, it links nothing twice. */
export async function claimSignIn(ticket: string): Promise<void> {
	const { post } = await import("@/shared/api");
	await post("/api/account/sso/claim", { ticket });
}

// Signing in by a code sent to an address (docs/account-controls.md § Signing in by email)

/** Whether this instance signs people in by email. An API from before it could has no answer. */
export async function getEmailDoor(): Promise<boolean> {
	try {
		return (await authGet<{ offered: boolean }>("/email")).offered;
	} catch (error) {
		if (error instanceof ApiError && error.statusCode === 404) return false;
		throw error;
	}
}

/** Mail a code. The same answer for every address: it says nothing of who has an account. */
export function startEmailSignIn(address: string): Promise<CodeSent> {
	return authPost("/email/start", { address });
}

/** What a right code came to: one of the three. */
export interface EmailSignedIn {
	token: string | null;
	second_factor: SecondStepNeeded | null;
	/** For an address on no account. */
	first_time: FirstTimeByEmail | null;
}

export interface FirstTimeByEmail {
	/** Why no account can be made now. */
	closed: FirstSignIn["closed"];
	/** Whether an account was made with this address, which was never confirmed there. */
	unconfirmed: boolean;
}

export function verifyEmailSignIn(ticket: string, code: string): Promise<EmailSignedIn> {
	return authPost("/email/verify", { ticket, code });
}

/** Make an account that the address opens, and answer its session. */
export async function createAccountByEmail(ticket: string): Promise<string> {
	return (await authPost<{ token: string }>("/email/create", { ticket })).token;
}

/** Let the address open the account signed in to since. Asked again, it changes nothing. */
export async function claimAddress(
	ticket: string,
): Promise<{ proved_at: string; signs_in_since: string }> {
	const { post } = await import("@/shared/api");
	return post("/api/account/addresses/claim", { ticket });
}

// The second step of a sign-in: no session yet, so the ticket is what it goes by.

/** A code from the app, or a recovery code, for the session. */
export async function finishSignIn(ticket: string, code: string): Promise<string> {
	return (await authPost<{ token: string }>("/second-factor", { ticket, code })).token;
}

/** Turn the app off for want of a code. Null where that was at once, else the day. */
export async function turnOffSigningIn(ticket: string): Promise<string | null> {
	const path = "/second-factor/turn-off";
	return (await authPost<{ goes_at: string | null }>(path, { ticket })).goes_at;
}

export async function logout(): Promise<void> {
	const { post } = await import("@/shared/api");
	await post("/api/account/logout");
}

/**
 * The token that takes the place of `sent`. Not through the API client, which goes on with
 * another tab's token where it finds `sent` replaced: the answer would then be for that
 * one, and whoever asked would not know which had ended. A failure is thrown, not
 * swallowed: a 401 ends the session and a network error or a 5xx does not (`endsSession`
 * in the auth store).
 */
export async function refreshToken(sent: string): Promise<string> {
	const { apiErrorFrom } = await import("@/shared/api");
	const response = await fetch(`${config.apiBaseUrl}/api/account/refresh`, {
		method: "POST",
		headers: { Authorization: `Bearer ${sent}` },
	});
	if (!response.ok) throw await apiErrorFrom(response, sent);
	return ((await response.json()) as { token: string }).token;
}

/**
 * Stay signed in here until 30 days go by without it, which takes a recent sign-in, or
 * no longer (docs/account-controls.md § Staying signed in).
 */
export async function staySignedIn(stay: boolean): Promise<void> {
	await renewWith("/api/account/stay-signed-in", { stay });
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
	await renewWith("/api/account/reauth/verify", { credential });
}

/** The same with a code from the authenticator app, or a recovery code. */
export async function reauthenticateWithCode(code: string): Promise<void> {
	await renewWith("/api/account/reauth/code", { code });
}

/** Mail a code to an address that opens the account, to show with it that it's the person. */
export async function sendConfirmCode(address: string): Promise<CodeSent> {
	const { post } = await import("@/shared/api");
	return post<CodeSent>("/api/account/reauth/email", { address });
}

/**
 * That code: for `act`, which the API does and this answers with, or else to renew the
 * sign-in. A right one is spent, also where the act is then refused.
 */
export async function confirmWithMailedCode(
	ticket: string,
	code: string,
	act?: WayInAct,
): Promise<WayInActed | null> {
	const path = "/api/account/reauth/email/verify";
	if (!act) {
		await renewWith(path, { ticket, code });
		return null;
	}
	const { post } = await import("@/shared/api");
	return (await post<{ done: WayInActed }>(path, { ticket, code, act })).done;
}

/** The API ends the token in hand, and the one it answers with takes its place. */
async function renewWith<T extends { token: string }>(path: string, body: unknown): Promise<T> {
	const { postForToken } = await import("@/shared/api");
	return postForToken<T>(path, body, ({ token }) => setSessionToken(token));
}

/**
 * Remove a way in or keep one that is to go, or the authenticator app, signed for
 * with a passkey.
 */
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

// The authenticator app (docs/account-controls.md § The authenticator app)

export interface AppSetup {
	/** For the app: as text, and as the address behind the QR code. */
	secret: string;
	uri: string;
	/** Goes back with the app's first code. */
	setup: string;
}

/** A new secret for an app, which takes a recent sign-in. Nothing is on yet. */
export async function startAppSetup(): Promise<AppSetup> {
	const { post } = await import("@/shared/api");
	return post<AppSetup>("/api/account/second-factor/start");
}

/**
 * Turn it on with the app's first code, and answer the recovery codes, which are
 * never shown again. The API ends every other sign-in, and the token in hand too:
 * the one it answers with takes its place.
 */
export async function turnOnApp(setup: string, code: string): Promise<string[]> {
	const { recovery_codes } = await renewWith<{ recovery_codes: string[]; token: string }>(
		"/api/account/second-factor/turn-on",
		{ setup, code },
	);
	return recovery_codes;
}

/** New recovery codes in place of the old ones, for a code. */
export async function newRecoveryCodes(code: string): Promise<string[]> {
	const { post } = await import("@/shared/api");
	const path = "/api/account/second-factor/recovery-codes";
	return (await post<{ recovery_codes: string[] }>(path, { code })).recovery_codes;
}

/** Turn it off at once, or call its removal off, for a code. */
export async function actOnAppWithCode(act: WayInAct["act"], code: string): Promise<void> {
	const { post } = await import("@/shared/api");
	await post(`/api/account/second-factor/${act === "remove" ? "turn-off" : "keep"}`, { code });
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

/** What the person is called; with nothing in it, they go by their address. */
export async function setName(name: string): Promise<void> {
	const { put } = await import("@/shared/api");
	await put("/api/account/name", { display_name: name });
}

// The addresses on the account (docs/account-controls.md § Addresses). Each but the
// code itself takes a recent sign-in.

/**
 * Mail a code to an address, to add it or to confirm the main one. With `toSignIn`, to
 * one on the account already, which is to open it.
 */
export async function sendAddressCode(address: string, toSignIn = false): Promise<CodeSent> {
	const { post } = await import("@/shared/api");
	return post<CodeSent>("/api/account/addresses/code", {
		address,
		...(toSignIn && { to_sign_in: true }),
	});
}

/** The code, which a right answer spends. */
export async function proveAddress(
	ticket: string,
	code: string,
): Promise<{ address: string; proved_at: string }> {
	const { post } = await import("@/shared/api");
	return post("/api/account/addresses/prove", { ticket, code });
}

/** The code for an address to open the account from now on. */
export async function letAddressSignIn(
	ticket: string,
	code: string,
): Promise<{ address: string; signs_in_since: string }> {
	const { post } = await import("@/shared/api");
	return post("/api/account/addresses/sign-in", { ticket, code });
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

/**
 * The passkey a refused sign-up left on this device signs nobody in, so whatever keeps
 * it is told to stop offering it. As above, not every browser can say so.
 */
export function forgetPasskey(options: PublicKeyCredentialCreationOptionsJSON, id: string): void {
	const keeper = window.PublicKeyCredential as
		| { signalUnknownCredential?: (gone: { rpId: string; credentialId: string }) => Promise<void> }
		| undefined;
	const rpId = options.rp?.id ?? window.location.hostname;
	try {
		keeper?.signalUnknownCredential?.({ rpId, credentialId: id })?.catch(() => {});
	} catch {
		// It can be there and refuse.
	}
}
