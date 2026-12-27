/**
 * Organisation TanStack Query Hooks (docs/organisations.md).
 *
 * Every read hangs off `organisationsRootKey`. A write that changes what a
 * member sees of their own projects — joining, leaving, being assigned,
 * connecting a project — also invalidates the project list, since an
 * organisation's project is on it or not because of these.
 */
import {
	keepPreviousData,
	queryOptions,
	useInfiniteQuery,
	useMutation,
	useQuery,
	useQueryClient,
} from "@tanstack/react-query";
import { projectKeys } from "@/entities/project";
import { sessionKeys } from "@/entities/session";
import type { ApiContract } from "@/shared/api";
import { assistantNotesRootKey, organisationsRootKey } from "@/shared/api";
import type {
	CompanyDay,
	ContractReach,
	InviteInput,
	OrganisationInput,
	OrgProjectInput,
	OrgRole,
	TeamInput,
} from "../model";
import {
	adjustManagedBalance,
	assignMember,
	beginClosing,
	cancelClosing,
	connectProject,
	createInvite,
	createOrganisation,
	createOrgProject,
	createTeam,
	decideAbsenceRequest,
	decideJoinRequest,
	decideTimesheet,
	deleteOrganisation,
	deleteTeam,
	enterTime,
	fetchAbsenceRequests,
	fetchArchive,
	fetchAuditLog,
	fetchCompanyHolidays,
	fetchInvitations,
	fetchInvitePreview,
	fetchInvites,
	fetchJoinRequests,
	fetchManagedContract,
	fetchMembers,
	fetchMembership,
	fetchMemberships,
	fetchMyAuditLog,
	fetchOrgProjects,
	fetchReachBalances,
	fetchRecord,
	fetchTeams,
	fetchTimesheetFigures,
	fetchTimesheets,
	fetchVisible,
	joinOrganisation,
	leaveOrganisation,
	mergeOrgProject,
	removeMember,
	reopenTimesheet,
	requestAbsence,
	revokeInvite,
	setCompanyHolidays,
	setManagedContract,
	setMemberRole,
	submitTimesheet,
	unassignMember,
	updateOrganisation,
	updateOrgProject,
	updateTeam,
	withdrawAbsenceRequest,
} from "./organisationApi";

export const organisationKeys = {
	all: organisationsRootKey,
	memberships: () => [...organisationKeys.all, "memberships"] as const,
	invitations: () => [...organisationKeys.all, "invitations"] as const,
	preview: (token: string) => [...organisationKeys.all, "join", token] as const,
	one: (id: string) => [...organisationKeys.all, "one", id] as const,
	members: (id: string) => [...organisationKeys.one(id), "members"] as const,
	invites: (id: string) => [...organisationKeys.one(id), "invites"] as const,
	requests: (id: string) => [...organisationKeys.one(id), "requests"] as const,
	projects: (id: string) => [...organisationKeys.one(id), "projects"] as const,
	record: (id: string, month: string) => [...organisationKeys.one(id), "record", month] as const,
	teams: (id: string) => [...organisationKeys.one(id), "teams"] as const,
	absenceRequests: (id: string, pending: boolean) =>
		[...organisationKeys.one(id), "absence-requests", pending ? "pending" : "all"] as const,
	timesheets: (id: string, month: string | undefined) =>
		[...organisationKeys.one(id), "timesheets", month ?? "all"] as const,
	timesheetFigures: (id: string, sheetId: string) =>
		[...organisationKeys.one(id), "timesheet-figures", sheetId] as const,
	managedContract: (id: string, projectId: string, userId: string) =>
		[...organisationKeys.one(id), "managed-contract", projectId, userId] as const,
	// Nothing asked has a key of its own: a query that is off still shows what its key
	// holds, and in a key undefined is the same as null, which is a choice.
	reachBalances: (
		id: string,
		projectId: string,
		userId: string,
		reach: ContractReach | null | undefined,
	) =>
		[
			...organisationKeys.managedContract(id, projectId, userId),
			"balances",
			reach === undefined ? "none" : reach,
		] as const,
	companyHolidays: (id: string, projectId: string, year: number) =>
		[...organisationKeys.one(id), "company-holidays", projectId, year] as const,
	audit: (id: string) => [...organisationKeys.one(id), "audit"] as const,
	myAudit: (id: string) => [...organisationKeys.one(id), "my-audit"] as const,
	visible: (id: string, month: string) => [...organisationKeys.one(id), "visible", month] as const,
	archive: (id: string) => [...organisationKeys.one(id), "archive"] as const,
};

// The three lists something can wait in, as options: `useWaitingDecisions` asks for
// them for several organisations at once, under the same keys as the hooks below.
export const joinRequestsQuery = (organisationId: string) =>
	queryOptions({
		queryKey: organisationKeys.requests(organisationId),
		queryFn: () => fetchJoinRequests(organisationId),
	});
export const absenceRequestsQuery = (organisationId: string, pending: boolean) =>
	queryOptions({
		queryKey: organisationKeys.absenceRequests(organisationId, pending),
		queryFn: () => fetchAbsenceRequests(organisationId, pending),
	});
export const timesheetsQuery = (organisationId: string, month?: string) =>
	queryOptions({
		queryKey: organisationKeys.timesheets(organisationId, month),
		queryFn: () => fetchTimesheets(organisationId, month),
	});

/** Every organisation the caller is or was in. */
export function useMemberships() {
	return useQuery({
		queryKey: organisationKeys.memberships(),
		queryFn: fetchMemberships,
		staleTime: 30_000,
	});
}

export function useMembership(organisationId: string | undefined) {
	return useQuery({
		queryKey: organisationKeys.one(organisationId ?? ""),
		queryFn: () => fetchMembership(organisationId ?? ""),
		enabled: Boolean(organisationId),
		// A membership that ended answers 404; asking again would not change it.
		retry: false,
	});
}

export function useInvitations() {
	return useQuery({
		queryKey: organisationKeys.invitations(),
		queryFn: fetchInvitations,
		staleTime: 60_000,
	});
}

export function useInvitePreview(token: string | undefined) {
	return useQuery({
		queryKey: organisationKeys.preview(token ?? ""),
		queryFn: () => fetchInvitePreview(token ?? ""),
		enabled: Boolean(token),
		retry: false,
	});
}

export function useMembers(organisationId: string, options: { enabled?: boolean } = {}) {
	return useQuery({
		queryKey: organisationKeys.members(organisationId),
		queryFn: () => fetchMembers(organisationId),
		enabled: options.enabled ?? true,
	});
}

export function useInvites(organisationId: string, options: { enabled?: boolean } = {}) {
	return useQuery({
		queryKey: organisationKeys.invites(organisationId),
		queryFn: () => fetchInvites(organisationId),
		enabled: options.enabled ?? true,
	});
}

export function useJoinRequests(organisationId: string, options: { enabled?: boolean } = {}) {
	return useQuery({ ...joinRequestsQuery(organisationId), enabled: options.enabled ?? true });
}

export function useOrgProjects(organisationId: string, options: { enabled?: boolean } = {}) {
	return useQuery({
		queryKey: organisationKeys.projects(organisationId),
		queryFn: () => fetchOrgProjects(organisationId),
		enabled: options.enabled ?? true,
	});
}

/** What the organisation sees in a month. Admins. */
export function useOrgRecord(
	organisationId: string,
	month: string,
	options: { enabled?: boolean } = {},
) {
	return useQuery({
		queryKey: organisationKeys.record(organisationId, month),
		queryFn: () => fetchRecord(organisationId, month),
		enabled: options.enabled ?? true,
		// The month stepper keeps the month it has while the next arrives,
		// rather than emptying the page between two reads.
		placeholderData: keepPreviousData,
		// A refusal (403 to a member, 404 to a non-member) is an answer, not a
		// hiccup: asking twice more only delays showing it.
		retry: false,
	});
}

/** What the organisation sees of the caller in a month. */
export function useVisible(organisationId: string, month: string) {
	return useQuery({
		queryKey: organisationKeys.visible(organisationId, month),
		queryFn: () => fetchVisible(organisationId, month),
		placeholderData: keepPreviousData,
		retry: false,
	});
}

export function useArchive(organisationId: string) {
	return useQuery({
		queryKey: organisationKeys.archive(organisationId),
		queryFn: () => fetchArchive(organisationId),
		retry: false,
	});
}

/**
 * The organisation's own reads, after a write to it: that organisation's
 * key and its children, plus the caller's membership list, whose rows wear
 * the name and standing a write may have moved. With no id (creating,
 * joining by token) everything under the root refreshes — the id is in the
 * answer, not the call. Scoped, because every decision used to refetch
 * every organisation's members, record months and audit log.
 */
function useInvalidateOrganisation(organisationId?: string) {
	const queryClient = useQueryClient();
	return () =>
		Promise.all([
			queryClient.invalidateQueries({
				queryKey: organisationId ? organisationKeys.one(organisationId) : organisationKeys.all,
			}),
			queryClient.invalidateQueries({ queryKey: organisationKeys.memberships() }),
		]);
}

/**
 * After a write that changes what is on the caller's own timeline: the
 * organisation's reads, the project list (an organisation's project appears
 * or leaves it), the sessions (an entry's stamp moves with its project) and
 * the notes assistants left (a merge moves them).
 */
function useInvalidateTimeline(organisationId?: string) {
	const queryClient = useQueryClient();
	const organisation = useInvalidateOrganisation(organisationId);
	return () =>
		Promise.all([
			organisation(),
			queryClient.invalidateQueries({ queryKey: projectKeys.all }),
			queryClient.invalidateQueries({ queryKey: sessionKeys.all }),
			queryClient.invalidateQueries({ queryKey: assistantNotesRootKey }),
		]);
}

export function useCreateOrganisation() {
	const invalidate = useInvalidateOrganisation();
	return useMutation({
		mutationFn: (input: OrganisationInput) => createOrganisation(input),
		onSuccess: invalidate,
	});
}

export function useUpdateOrganisation(organisationId: string) {
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: (input: OrganisationInput) => updateOrganisation(organisationId, input),
		// The name and logo mark every member's project list.
		onSuccess: invalidate,
	});
}

export function useBeginClosing(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: (closesOn: string | null) => beginClosing(organisationId, closesOn),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useCancelClosing(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: () => cancelClosing(organisationId),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useDeleteOrganisation(organisationId: string) {
	// Deletion hands members personal copies of its projects: every root.
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: () => deleteOrganisation(organisationId),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useSetMemberRole(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: ({ userId, role }: { userId: string; role: OrgRole }) =>
			setMemberRole(organisationId, userId, role),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useRemoveMember(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: (userId: string) => removeMember(organisationId, userId),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useLeaveOrganisation(organisationId: string) {
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: () => leaveOrganisation(organisationId),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useCreateInvite(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: (input: InviteInput) => createInvite(organisationId, input),
		onSuccess: invalidate,
	});
}

export function useRevokeInvite(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: (inviteId: string) => revokeInvite(organisationId, inviteId),
		onSuccess: invalidate,
	});
}

export function useJoinOrganisation() {
	const invalidate = useInvalidateTimeline();
	return useMutation({
		mutationFn: (token: string) => joinOrganisation(token),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useDecideJoinRequest(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: ({
			requestId,
			decision,
		}: {
			requestId: string;
			decision: "approved" | "declined";
		}) => decideJoinRequest(organisationId, requestId, decision),
		onSuccess: invalidate,
	});
}

export function useCreateOrgProject(organisationId: string) {
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: (input: OrgProjectInput) => createOrgProject(organisationId, input),
		onSuccess: invalidate,
	});
}

export function useUpdateOrgProject(organisationId: string) {
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: ({ projectId, input }: { projectId: string; input: OrgProjectInput }) =>
			updateOrgProject(organisationId, projectId, input),
		onSuccess: invalidate,
	});
}

export function useMergeOrgProject(organisationId: string) {
	// The merged-away project leaves every member's own list, so the
	// project and session roots refresh with the organisation's.
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: ({ projectId, into }: { projectId: string; into: string }) =>
			mergeOrgProject(organisationId, projectId, into),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useAssignMembers(organisationId: string) {
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: async ({ projectId, userIds }: { projectId: string; userIds: string[] }) => {
			// One PUT per member, in order. Assigning is idempotent on the
			// server — an already-active assignment is returned, not doubled —
			// so sending the whole pick again after a failure partway is safe.
			const assigned = [];
			for (const userId of userIds) {
				assigned.push(await assignMember(organisationId, projectId, userId));
			}
			return assigned;
		},
		// A failure partway has still assigned everyone before it.
		onSettled: invalidate,
	});
}

export function useUnassignMember(organisationId: string) {
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: ({ projectId, userId }: { projectId: string; userId: string }) =>
			unassignMember(organisationId, projectId, userId),
		onSuccess: invalidate,
	});
}

/** Connect one of the caller's own projects; see `connectProject`. */
export function useConnectProject() {
	const invalidate = useInvalidateTimeline();
	return useMutation({
		mutationFn: ({
			organisationId,
			projectId,
			shareFrom,
		}: {
			organisationId: string;
			projectId: string;
			shareFrom: string | null;
		}) => connectProject(organisationId, projectId, shareFrom),
		onSuccess: invalidate,
		// A 409 is an answer the dialog shows, not something to send twice.
		retry: false,
	});
}

// --- Employment (docs/organisations.md, stages 3 and 4) -----------------------

export function useTeams(organisationId: string, options: { enabled?: boolean } = {}) {
	return useQuery({
		queryKey: organisationKeys.teams(organisationId),
		queryFn: () => fetchTeams(organisationId),
		enabled: options.enabled ?? true,
		retry: false,
	});
}

export function useSaveTeam(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: ({ teamId, input }: { teamId?: string; input: TeamInput }) =>
			teamId ? updateTeam(organisationId, teamId, input) : createTeam(organisationId, input),
		onSuccess: invalidate,
	});
}

export function useDeleteTeam(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: (teamId: string) => deleteTeam(organisationId, teamId),
		onSuccess: invalidate,
	});
}

/**
 * The contract on an assignment. Read again whenever it is opened, since a
 * write sends the whole of it: the cached one may miss what was changed since.
 */
export function useManagedContract(
	organisationId: string,
	projectId: string,
	userId: string,
	options: { enabled?: boolean } = {},
) {
	return useQuery({
		queryKey: organisationKeys.managedContract(organisationId, projectId, userId),
		queryFn: () => fetchManagedContract(organisationId, projectId, userId),
		refetchOnMount: "always",
		enabled: options.enabled ?? true,
		retry: false,
	});
}

/**
 * What a choice of hours does to today's balance; `reach` undefined asks nothing.
 * Without an answer, as from an API older than the read, nothing is said.
 */
export function useReachBalances(
	organisationId: string,
	projectId: string,
	userId: string,
	reach: ContractReach | null | undefined,
) {
	return useQuery({
		queryKey: organisationKeys.reachBalances(organisationId, projectId, userId, reach),
		queryFn: () => fetchReachBalances(organisationId, projectId, userId, reach ?? null),
		enabled: reach !== undefined,
		staleTime: 0,
		gcTime: 0,
		retry: false,
	});
}

export function useSetManagedContract(organisationId: string) {
	// The member's week and contract panels read the assignment's contract,
	// so the project root refreshes too.
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: ({
			projectId,
			userId,
			contract,
			managed,
			reach,
		}: {
			projectId: string;
			userId: string;
			contract: ApiContract | null;
			managed: boolean;
			reach?: ContractReach | null;
		}) => setManagedContract(organisationId, projectId, userId, contract, managed, reach),
		onSuccess: invalidate,
		retry: false,
	});
}

/** One year of the company holidays everybody on a project has. */
export function useCompanyHolidays(organisationId: string, projectId: string, year: number) {
	return useQuery({
		queryKey: organisationKeys.companyHolidays(organisationId, projectId, year),
		queryFn: () => fetchCompanyHolidays(organisationId, projectId, year),
		retry: false,
	});
}

/** Writes a year's changes to every contract the organisation manages on a project. */
export function useSetCompanyHolidays(organisationId: string) {
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: ({
			projectId,
			...input
		}: {
			projectId: string;
			year: number;
			days: CompanyDay[];
			remove: string[];
		}) => setCompanyHolidays(organisationId, projectId, input),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useAdjustManagedBalance(organisationId: string) {
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: ({
			projectId,
			userId,
			input,
		}: {
			projectId: string;
			userId: string;
			input: Parameters<typeof adjustManagedBalance>[3];
		}) => adjustManagedBalance(organisationId, projectId, userId, input),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useEnterTime(organisationId: string) {
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: ({
			projectId,
			userId,
			input,
		}: {
			projectId: string;
			userId: string;
			input: { start: string; end: string; note?: string };
		}) => enterTime(organisationId, projectId, userId, input),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useAbsenceRequests(
	organisationId: string,
	options: { pending?: boolean; enabled?: boolean } = {},
) {
	return useQuery({
		...absenceRequestsQuery(organisationId, options.pending ?? false),
		enabled: options.enabled ?? true,
	});
}

/** One write a day, in order: the first refusal ends the run, and what landed
 * before it stays, so the lists are read again either way. */
async function inOrder<T>(items: T[], write: (item: T) => Promise<unknown>): Promise<void> {
	for (const item of items) await write(item);
}

export function useRequestAbsence(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: ({
			dates,
			...ask
		}: {
			projectId: string;
			dates: string[];
			type: "vacation" | "sick" | "other";
			halfDay: boolean;
			note?: string;
		}) => inOrder(dates, (date) => requestAbsence(organisationId, { ...ask, date })),
		onSettled: invalidate,
		retry: false,
	});
}

export function useDecideAbsenceRequest(organisationId: string) {
	// Approval books the absence on the member's project: their panels read it.
	const invalidate = useInvalidateTimeline(organisationId);
	return useMutation({
		mutationFn: ({
			requestIds,
			approve,
			comment,
		}: {
			requestIds: string[];
			approve: boolean;
			comment?: string;
		}) =>
			inOrder(requestIds, (requestId) =>
				decideAbsenceRequest(organisationId, requestId, approve, comment),
			),
		onSettled: invalidate,
		retry: false,
	});
}

export function useWithdrawAbsenceRequest(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: (requestIds: string[]) =>
			inOrder(requestIds, (requestId) => withdrawAbsenceRequest(organisationId, requestId)),
		onSettled: invalidate,
		retry: false,
	});
}

export function useTimesheets(
	organisationId: string,
	options: { month?: string; enabled?: boolean } = {},
) {
	return useQuery({
		...timesheetsQuery(organisationId, options.month),
		enabled: options.enabled ?? true,
	});
}

/** The figures an approval would freeze, asked for afresh each time the
 * dialog opens: an entry corrected since would make a kept answer wrong. */
export function useTimesheetFigures(organisationId: string, sheetId: string) {
	return useQuery({
		queryKey: organisationKeys.timesheetFigures(organisationId, sheetId),
		queryFn: () => fetchTimesheetFigures(organisationId, sheetId),
		staleTime: 0,
		gcTime: 0,
		retry: false,
	});
}

export function useSubmitTimesheet(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: ({ projectId, month }: { projectId: string; month: string }) =>
			submitTimesheet(organisationId, projectId, month),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useDecideTimesheet(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: ({
			sheetId,
			approve,
			comment,
		}: {
			sheetId: string;
			approve: boolean;
			comment?: string;
		}) => decideTimesheet(organisationId, sheetId, approve, comment),
		onSuccess: invalidate,
		retry: false,
	});
}

export function useReopenTimesheet(organisationId: string) {
	const invalidate = useInvalidateOrganisation(organisationId);
	return useMutation({
		mutationFn: ({ sheetId, reason }: { sheetId: string; reason: string }) =>
			reopenTimesheet(organisationId, sheetId, reason),
		onSuccess: invalidate,
		retry: false,
	});
}

/** The API pages the log at 100; a full page means there may be more. */
const AUDIT_PAGE = 100;

export function useAuditLog(organisationId: string, options: { enabled?: boolean } = {}) {
	return useInfiniteQuery({
		queryKey: organisationKeys.audit(organisationId),
		queryFn: ({ pageParam }) => fetchAuditLog(organisationId, pageParam),
		initialPageParam: undefined as string | undefined,
		// Newest first: the next page is everything before the oldest shown.
		getNextPageParam: (lastPage) =>
			lastPage.length === AUDIT_PAGE ? lastPage[lastPage.length - 1].at : undefined,
		enabled: options.enabled ?? true,
		retry: false,
	});
}

/**
 * The audit log's entries about the caller, a few at a time: they sit in a
 * section that is read rather than searched, so the latest come first and
 * "Show earlier" pages back by instant.
 */
const MY_AUDIT_PAGE = 5;

export function useMyAuditLog(organisationId: string, options: { enabled?: boolean } = {}) {
	return useInfiniteQuery({
		queryKey: organisationKeys.myAudit(organisationId),
		queryFn: ({ pageParam }) => fetchMyAuditLog(organisationId, MY_AUDIT_PAGE, pageParam),
		initialPageParam: undefined as string | undefined,
		getNextPageParam: (lastPage) =>
			lastPage.length === MY_AUDIT_PAGE ? lastPage[lastPage.length - 1].at : undefined,
		enabled: options.enabled ?? true,
		retry: false,
	});
}
