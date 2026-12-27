/**
 * Auth Feature
 *
 * Three independent ways into an account:
 * - WebAuthn/Passkey — Beats' own registration and login.
 * - Single sign-on through OpenID Connect providers — one button per provider
 *   the API offers, none when it offers none. Linking an identity to an
 *   existing account is done from Settings; both come back to
 *   `/auth/callback/<provider>`.
 * - A code sent to an address the person has let sign them in, where the API
 *   offers that.
 * Each confirms it's the person, and signs for removing one (`useWayInActs`).
 * Where the account has an authenticator app, every way but a passkey ends in
 * `SecondStep`.
 */

// API
export type {
	AddressInfo,
	CredentialInfo,
	EmailSignedIn,
	LinkedIdentity,
	SecondFactorInfo,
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
	newRecoveryCodes,
	removeAddress,
	setName,
	signOutEverywhere,
	startAppSetup,
	startSsoLink,
	staySignedIn,
	takeSsoState,
} from "./api/authApi";
export {
	addressesQuery,
	displayNameQuery,
	emailDoorQuery,
	linkedSignInsQuery,
	passkeysQuery,
	personNameQuery,
	secondFactorQuery,
	waysInChanged,
	waysInQuery,
} from "./api/queries";
// Components
export { AppSetUp } from "./components/AppSetUp";
export { ClaimSignIn } from "./components/ClaimSignIn";
export { CodeEntry } from "./components/CodeEntry";
export { AppCodeField, CodeField } from "./components/CodeField";
export { EmailSignIn } from "./components/EmailSignIn";
export { Failure } from "./components/Failure";
export { FirstByEmail } from "./components/FirstByEmail";
export { FirstSignIn } from "./components/FirstSignIn";
export { NewAccountOffer } from "./components/NewAccountOffer";
export { RecoveryCodes } from "./components/RecoveryCodes";
export { SecondStep } from "./components/SecondStep";
export { SignInForm } from "./components/SignInForm";
export { useAttempt } from "./components/useAttempt";
export { useFreshSignIn } from "./components/useFreshSignIn";
export { useProveAddress } from "./components/useProveAddress";
export { rememberActed, saidOf, useWayInActs } from "./components/useWayInActs";
export { begin, whereNext } from "./lib/begin";
export type { CodeWaiting } from "./lib/codeWaiting";
export { comeBackHere } from "./lib/comeBackHere";
export { emailSignInWaiting, forgetEmailSignIn, keepEmailSignIn } from "./lib/emailSignIn";
export {
	type FirstSignInWaiting,
	firstByEmail,
	firstSignInWaiting,
	forgetFirstSignIn,
	keepFirstSignIn,
} from "./lib/firstSignIn";
export { forgetNewAccount, keepNewAccount, newAccountThrough } from "./lib/newAccount";
export { passkeyNotAdded } from "./lib/passkeyNotAdded";
export {
	forgetSecondStep,
	keepSecondStep,
	type SecondStepWaiting,
	secondStepWaiting,
} from "./lib/secondStepWaiting";
export { signUpWaiting } from "./lib/signUpWaiting";
// What this browser has told the person of (`widgets/new-access`)
export {
	type AccessKind,
	appsThoughtOn,
	onToldChange,
	readOwn,
	readTold,
	rememberOwn,
	rememberOwnLink,
	rememberOwnPasskey,
	rememberSignUp,
	withAppsOff,
	writeTold,
} from "./lib/told";
export type { UserInfo as UserState } from "./stores/authStore";
// Store
export {
	clearSessionToken,
	dropSessionToken,
	getAuthUserKey,
	getSessionToken,
	heldSessionToken,
	holdsSession,
	initializeAuth,
	replacedToken,
	setSessionToken,
	setUser,
	subscribeToAuth,
	takeUpSession,
	useAuth,
	useStaysSignedIn,
} from "./stores/authStore";
