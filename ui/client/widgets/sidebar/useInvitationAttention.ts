/**
 * How many invitations addressed to this account are waiting, for the
 * Organisations nav item (docs/organisations.md, decision 11). No invitation is mailed, so the nav is where an invitation is found;
 * a failed read lights nothing.
 */

import { useInvitations } from "@/entities/organisation";

export function useInvitationAttention(): number {
	const { data, isError } = useInvitations();
	return isError ? 0 : (data?.length ?? 0);
}
