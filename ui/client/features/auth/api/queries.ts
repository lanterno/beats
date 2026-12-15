/**
 * The ways to sign in to the account: the reads the lists in Settings → Security
 * share with the notice of a new one (`widgets/new-access`), so that one removed
 * in a list is gone from both. Kept apart by account, as the assistants' are.
 */
import { queryOptions } from "@tanstack/react-query";
import { sessionAccountId } from "@/shared/session";
import { getCurrentUser, listCredentials } from "./authApi";

export const passkeysQuery = () =>
	queryOptions({
		queryKey: ["passkeys", sessionAccountId()],
		queryFn: () => listCredentials(),
	});

export const linkedSignInsQuery = () =>
	queryOptions({
		queryKey: ["linked-sign-ins", sessionAccountId()],
		queryFn: async () => (await getCurrentUser()).identities,
	});
