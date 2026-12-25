/**
 * The ways to sign in to the account: the reads the lists in Settings → Security
 * share with the notices (`widgets/new-access`), so that one removed in a list is
 * gone from both. Kept apart by account, as the assistants' are.
 */
import { type QueryClient, queryOptions } from "@tanstack/react-query";
import { sessionAccountId } from "@/shared/session";
import { getCurrentUser, getEmailDoor, listCredentials, type UserInfo } from "./authApi";

export const passkeysQuery = () =>
	queryOptions({
		queryKey: ["passkeys", sessionAccountId()],
		queryFn: () => listCredentials(),
	});

/** Whether this instance signs people in by email: the deployment's, not the account's. */
export const emailDoorQuery = () =>
	queryOptions({ queryKey: ["email-door"], queryFn: getEmailDoor, staleTime: 10 * 60_000 });

const accountKey = () => ["account", sessionAccountId()] as const;
const identitiesOf = (user: UserInfo) => user.identities;
const waysOf = (user: UserInfo) => user.ways_in;
const addressesOf = ({ sends_mail, addresses }: UserInfo) => ({
	/** Whether one can be confirmed here. */
	sendsMail: sends_mail ?? false,
	/** Undefined where the API is from before there were any. */
	addresses,
});

export const linkedSignInsQuery = () =>
	queryOptions({
		queryKey: accountKey(),
		queryFn: () => getCurrentUser(),
		select: identitiesOf,
	});

/** The same answer as `linkedSignInsQuery`'s, read for what may be done about each. */
export const waysInQuery = () =>
	queryOptions({
		queryKey: accountKey(),
		queryFn: () => getCurrentUser(),
		select: waysOf,
	});

/** And read for the addresses on the account. */
export const addressesQuery = () =>
	queryOptions({
		queryKey: accountKey(),
		queryFn: () => getCurrentUser(),
		select: addressesOf,
	});

/** What the person knows the account by: a provider's may have an invented address. */
const nameOf = ({ email, display_name }: UserInfo) =>
	email.endsWith(".invalid") ? (display_name ?? email) : email;

export const accountNameQuery = () =>
	queryOptions({
		queryKey: accountKey(),
		queryFn: () => getCurrentUser(),
		select: nameOf,
	});

/** The name set on the account, or none. */
export const displayNameQuery = () =>
	queryOptions({
		queryKey: accountKey(),
		queryFn: () => getCurrentUser(),
		select: (user: UserInfo) => user.display_name ?? "",
	});

const personOf = (user: UserInfo) => user.display_name || nameOf(user);

/** What to call the person on a sheet that goes to somebody else: their name if the account has one. */
export const personNameQuery = () =>
	queryOptions({
		queryKey: accountKey(),
		queryFn: () => getCurrentUser(),
		select: personOf,
	});

const appOf = (user: UserInfo) => user.second_factor ?? null;

/** And read for the authenticator app: null where the API is from before there was one. */
export const secondFactorQuery = () =>
	queryOptions({
		queryKey: accountKey(),
		queryFn: () => getCurrentUser(),
		select: appOf,
	});

/** After one was added, removed or kept, or an address or the
 * authenticator app was changed. Done once what is on show has been read again. */
export async function waysInChanged(cache: QueryClient): Promise<void> {
	await Promise.all([
		cache.invalidateQueries({ queryKey: passkeysQuery().queryKey }),
		cache.invalidateQueries({ queryKey: accountKey() }),
	]);
}
