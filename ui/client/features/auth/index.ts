/**
 * Auth Feature
 *
 * Two independent ways into an account:
 * - WebAuthn/Passkey — Beats' own registration and login.
 * - Single sign-on through OpenID Connect providers — one button per provider
 *   the API offers, none when it offers none. Linking an identity to an
 *   existing account is done from Settings; both come back to `/auth/callback`.
 * Either confirms it's the person, and signs for removing one (`useWayInActs`).
 */

// API
export type {
	AddressInfo,
	CredentialInfo,
	LinkedIdentity,
	SSOComplete,
	SSOProvider,
	UserInfo,
	WayIn,
} from "./api/authApi";
export {
	addPasskey,
	completeSso,
	getCurrentUser,
	getSsoProviders,
	listCredentials,
	logout,
	makeAddressMain,
	removeAddress,
	signOutEverywhere,
	startSsoLink,
	takeSsoState,
} from "./api/authApi";
export {
	addressesQuery,
	linkedSignInsQuery,
	passkeysQuery,
	waysInChanged,
	waysInQuery,
} from "./api/queries";
// Components
export { default as AuthModal } from "./components/AuthModal";
export { CodeEntry } from "./components/CodeEntry";
export { useFreshSignIn } from "./components/useFreshSignIn";
export { useProveAddress } from "./components/useProveAddress";
export { saidOf, useWayInActs } from "./components/useWayInActs";
export { comeBackHere } from "./lib/comeBackHere";
export { forgetSignUp, signUpWaiting } from "./lib/signUpWaiting";
// What this browser has told the person of (`widgets/new-access`)
export {
	type AccessKind,
	onToldChange,
	readOwn,
	readTold,
	rememberOwn,
	rememberOwnPasskey,
	writeTold,
} from "./lib/told";
export type { UserInfo as UserState } from "./stores/authStore";
// Store
export {
	clearSessionToken,
	dropSessionToken,
	getAuthUserKey,
	getSessionToken,
	initializeAuth,
	replacedToken,
	setSessionToken,
	setUser,
	subscribeToAuth,
	useAuth,
} from "./stores/authStore";
