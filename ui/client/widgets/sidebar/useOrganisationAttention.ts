/**
 * What the Organisations nav item wears: how much waits there, and what it is
 * in words. Invitations to this account, which nobody mails, and what this
 * person decides in the organisations they help run (docs/organisations.md,
 * decisions 11 and 27). Null when nothing waits.
 */

import { describeWaiting, useMemberships, useWaitingDecisions } from "@/entities/organisation";
import { useInvitationAttention } from "./useInvitationAttention";

export function useOrganisationAttention(): { count: number; label: string } | null {
	const invitations = useInvitationAttention();
	const waiting = [...useWaitingDecisions(useMemberships().data).values()];
	const all = {
		invitations,
		absences: waiting.reduce((sum, w) => sum + w.absences, 0),
		timesheets: waiting.reduce((sum, w) => sum + w.timesheets, 0),
		joinRequests: waiting.reduce((sum, w) => sum + w.joinRequests, 0),
	};
	const count = all.invitations + all.absences + all.timesheets + all.joinRequests;
	return count > 0
		? { count, label: `Organisations, ${count} waiting: ${describeWaiting(all)}` }
		: null;
}
