/**
 * Auth Feature
 *
 * Two independent ways into an account:
 * - WebAuthn/Passkey — Beats' own registration and login.
 * - Single sign-on through OpenID Connect providers — one button per provider
 *   the API offers, none when it offers none. Linking an identity to an
 *   existing account is done from Settings; both come back to `/auth/callback`.
 */

// API
export type {
	CredentialInfo,
	LinkedIdentity,
	SSOComplete,
	SSOProvider,
	UserInfo,
} from "./api/authApi";
export {
	addPasskey,
	completeSso,
	deleteCredential,
	getCurrentUser,
	getSsoProviders,
	listCredentials,
	logout,
	reauthenticate,
	signOutEverywhere,
	startSsoLink,
	takeSsoState,
	unlinkSsoIdentity,
} from "./api/authApi";
// Components
export { default as AuthModal } from "./components/AuthModal";
export { needsFreshSignIn, withFreshSignIn } from "./lib/freshSignIn";
export type { UserInfo as UserState } from "./stores/authStore";
// Store
export {
	clearSessionToken,
	getAuthUserKey,
	getSessionToken,
	initializeAuth,
	setSessionToken,
	setUser,
	subscribeToAuth,
	useAuth,
} from "./stores/authStore";
