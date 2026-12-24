import { useQuery } from "@tanstack/react-query";
import { get, organisationsRootKey, type Schemas } from "@/shared/api";
import { browserTimeZone } from "@/shared/lib";

export type MonthSheet = Schemas["MonthSheetResponse"];
export type SheetDay = Schemas["SheetDayResponse"];

/** What is printed is what the API holds now: never a sheet from before an edit. */
const FRESH = { staleTime: 0, gcTime: 0, retry: false } as const;

/** The caller's own month on a day job, in this browser's days as its CSV is. */
export function useOwnSheet(projectId: string, month: string, enabled: boolean) {
	return useQuery({
		queryKey: ["projects", projectId, "month-sheet", month],
		queryFn: async () => {
			const params = new URLSearchParams({ month, tz: browserTimeZone() });
			return [await get<MonthSheet>(`/api/projects/${projectId}/month-sheet?${params}`)];
		},
		enabled,
		...FRESH,
	});
}

/** The organisation's sheets of a month: its record's, or only the caller's (`visible`). */
export function useOrganisationSheets(
	organisationId: string,
	of: "record" | "visible",
	month: string,
	enabled: boolean,
) {
	return useQuery({
		queryKey: [...organisationsRootKey, organisationId, of, "sheets", month],
		queryFn: () =>
			get<MonthSheet[]>(
				`/api/organisations/${organisationId}/${of}/sheets?${new URLSearchParams({ month })}`,
			),
		enabled,
		...FRESH,
	});
}
