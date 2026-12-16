/**
 * The ways to sign in to the account: the reads the lists in Settings → Security
 * share with the notices (`widgets/new-access`), so that one removed in a list is
 * gone from both. Kept apart by account, as the assistants' are.
 */
import { type QueryClient, queryOptions } from "@tanstack/react-query";
import { sessionAccountId } from "@/shared/session";
import { getCurrentUser, listCredentials, type UserInfo } from "./authApi";

export const passkeysQuery = () =>
	queryOptions({
		queryKey: ["passkeys", sessionAccountId()],
		queryFn: () => listCredentials(),
	});

const accountKey = () => ["account", sessionAccountId()] as const;
const identitiesOf = (user: UserInfo) => user.identities;
const waysOf = (user: UserInfo) => user.ways_in;

export const linkedSignInsQuery = () =>
	queryOptions({
		queryKey: accountKey(),
		queryFn: getCurrentUser,
		select: identitiesOf,
	});

/** The same answer as `linkedSignInsQuery`'s, read for what may be done about each. */
export const waysInQuery = () =>
	queryOptions({
		queryKey: accountKey(),
		queryFn: getCurrentUser,
		select: waysOf,
	});

/** After one was added, removed or kept. Done once what is on show has been read again. */
export async function waysInChanged(cache: QueryClient): Promise<void> {
	await Promise.all([
		cache.invalidateQueries({ queryKey: passkeysQuery().queryKey }),
		cache.invalidateQueries({ queryKey: accountKey() }),
	]);
}
