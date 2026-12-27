/**
 * What waits on the caller's decision, per organisation (docs/organisations.md,
 * decision 27). One count for the organisation's tabs, its card on the index
 * and the sidebar, so the three never say different numbers; the lists they
 * lead to read the same queries. The API narrows a manager's to their teams.
 */

import { type UseQueryResult, useQueries } from "@tanstack/react-query";
import {
	canAdminister,
	decides,
	type Membership,
	requestRuns,
	type WaitingDecisions,
} from "../model";
import { absenceRequestsQuery, joinRequestsQuery, timesheetsQuery } from "./queries";

/**
 * The sidebar never unmounts, so nothing but coming back to the tab would read
 * these again: it is how somebody hears of a request made meanwhile.
 */
const KEPT_CURRENT = { staleTime: 60_000, refetchOnWindowFocus: true } as const;

/** A failed read counts nothing: a mark says that something waits, not that it may. */
function dataOf<T>(query: UseQueryResult<T[]> | undefined): T[] {
	return query && !query.isError ? (query.data ?? []) : [];
}

/** By organisation id. Asks nothing for a membership whose role decides nothing. */
export function useWaitingDecisions(
	memberships: Membership[] | undefined,
): ReadonlyMap<string, WaitingDecisions> {
	const deciding = (memberships ?? []).filter((m) => !m.leftAt && decides(m.role));
	const ids = deciding.map((m) => m.organisation.id);
	const adminIds = deciding.filter((m) => canAdminister(m.role)).map((m) => m.organisation.id);
	const absences = useQueries({
		queries: ids.map((id) => ({ ...absenceRequestsQuery(id, true), ...KEPT_CURRENT })),
	});
	const sheets = useQueries({
		queries: ids.map((id) => ({ ...timesheetsQuery(id), ...KEPT_CURRENT })),
	});
	const joins = useQueries({
		queries: adminIds.map((id) => ({ ...joinRequestsQuery(id), ...KEPT_CURRENT })),
	});
	return new Map(
		ids.map((id, i) => [
			id,
			{
				absences: requestRuns(dataOf(absences[i])).length,
				timesheets: dataOf(sheets[i]).filter((s) => s.status === "submitted").length,
				joinRequests: dataOf(joins[adminIds.indexOf(id)]).length,
			},
		]),
	);
}
