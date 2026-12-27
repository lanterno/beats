/**
 * Organisation Domain Types (docs/organisations.md).
 *
 * An organisation is a party that owns projects and reads the hours on
 * them. A person has one account and one timeline; joining an organisation
 * adds a membership, never a second account. What the organisation sees is
 * `Record`: finished entries on its own projects (start, end, hours, the
 * note), absences (date, type, half day), totals, and a contract's balance
 * — nothing about now, and nothing personal.
 */

import type { ProjectKind } from "@/entities/project";
import type { ApiContract } from "@/shared/api";

export type OrgRole = "owner" | "admin" | "manager" | "viewer" | "member";

export type WeekStart = "monday" | "saturday" | "sunday";

export interface Organisation {
	id: string;
	name: string;
	logoUrl?: string;
	weekStart: WeekStart;
	holidayCountry?: string;
	holidaySubdivision?: string;
	timezone: string;
	createdAt: string;
	/** Set while the organisation is closing (#347): the day it is deleted. */
	closesOn?: string;
	/** While its seats are not paid for: nobody can change it, or what is the
	 * organisation's to write (docs/organisations.md, decision 40). */
	readOnly?: boolean;
}

/** What an organisation is set up with: the fields its admins write. */
export interface OrganisationInput {
	name: string;
	logoUrl?: string;
	weekStart: WeekStart;
	holidayCountry?: string;
	holidaySubdivision?: string;
	timezone: string;
}

export type MembershipEnd = "left" | "removed" | "erased";

/** One of the caller's organisations, with their standing in it. */
export interface Membership {
	/** The caller's own id: which member row, or which timesheet, is theirs. */
	userId: string;
	organisation: Organisation;
	role: OrgRole;
	joinedAt: string;
	/** Set once the membership has ended; the archive is reached through it. */
	leftAt?: string;
	leftReason?: MembershipEnd;
}

/** A member as the organisation lists them. */
export interface Member {
	userId: string;
	name: string;
	email: string;
	/** Whether the address is known to be theirs. Undefined where nobody can say. */
	emailConfirmed?: boolean;
	role: OrgRole;
	joinedAt: string;
	leftAt?: string;
}

/** An invitation to one address, or with no email an invite link. */
export interface Invite {
	id: string;
	email?: string;
	role: OrgRole;
	requiresApproval: boolean;
	token: string;
	createdAt: string;
	expiresAt: string;
	acceptedAt?: string;
}

export interface InviteInput {
	email?: string;
	role: OrgRole;
	requiresApproval: boolean;
	expiresInDays: number;
}

/** The organisation as a joiner sees it before joining. */
export interface OrganisationCard {
	id: string;
	name: string;
	logoUrl?: string;
}

/**
 * An open invitation addressed to the caller's own address: who, and as
 * what. Not the token — the way in is the link the inviter passed on.
 */
export interface Invitation {
	role: OrgRole;
	expiresAt: string;
	organisation: OrganisationCard;
}

export interface InvitePreview {
	organisation: OrganisationCard;
	role: OrgRole;
	requiresApproval: boolean;
	/** To the caller's address, as opposed to a link anyone may use. */
	addressed: boolean;
	alreadyMember: boolean;
}

export type JoinResult =
	{ status: "joined"; membership: Membership } | { status: "pending"; membership?: undefined };

export interface JoinRequest {
	id: string;
	userId: string;
	name: string;
	email: string;
	/** Whether the address is known to be theirs. Undefined where nobody can say. */
	emailConfirmed?: boolean;
	/** What approving grants: the invite's role. */
	role: OrgRole;
	requestedAt: string;
}

/** One member on one of the organisation's projects. */
export interface Assignment {
	userId: string;
	name?: string;
	/** The instant from which the member's hours on the project are the organisation's. */
	sharedFrom: string;
	assignedAt: string;
	endedAt?: string;
	hasContract: boolean;
}

/** An organisation's project as the organisation sees it, with who is on it. */
export interface OrgProject {
	id: string;
	name: string;
	description?: string;
	color?: string;
	archived: boolean;
	kind: ProjectKind;
	githubRepo?: string;
	category?: string;
	members: Assignment[];
}

/** The organisation's fields of one of its projects. */
export interface OrgProjectInput {
	name: string;
	description?: string;
	color?: string;
	kind: ProjectKind;
	githubRepo?: string;
	category?: string;
	archived: boolean;
}

/** One finished entry as the organisation reads it. */
export interface RecordEntry {
	day: string; // YYYY-MM-DD, the local day it started on
	start: string; // ISO datetime
	end: string; // ISO datetime
	hours: number;
	note?: string;
}

export interface RecordAbsence {
	date: string;
	type: string;
	halfDay: boolean;
}

export interface MemberBalance {
	asOf: string;
	balance: number;
	opening: number;
	worked: number;
	expectedThrough: number;
	adjusted: number;
	/** The part of `worked` on other projects, where the contract counts those; absent when none. */
	workedElsewhere?: number;
}

export interface MemberTotals {
	entries: number;
	hours: number;
	first?: string;
	last?: string;
}

/** One member's slice of one project, as the organisation reads it. */
export interface HoursOn {
	projectId: string;
	name: string;
	hours: number;
}

export interface MemberRecord {
	userId: string;
	name: string;
	sharedFrom: string;
	/** Still assigned; false once they left the project or the organisation. */
	active: boolean;
	/** The month's hours on this project. */
	hours: number;
	/** The month's hours on other projects that the contract here counts; absent when none. */
	monthElsewhere?: number;
	/** The same, by project; none from an older API. */
	monthElsewhereOn: HoursOn[];
	entries: RecordEntry[];
	absences: RecordAbsence[];
	hasContract: boolean;
	balance?: MemberBalance;
	/** There is a balance, and the organisation may not read it. */
	balanceWithheld: boolean;
	totals: MemberTotals;
}

export interface ProjectRecord {
	project: Omit<OrgProject, "members">;
	members: MemberRecord[];
}

/**
 * What the organisation sees in a month — and, read through `/visible`,
 * what it sees of one member: the same shape from the same read.
 */
export interface OrgRecord {
	organisation: OrganisationCard;
	month: string; // YYYY-MM
	projects: ProjectRecord[];
}

export interface ArchiveProject {
	projectId: string;
	name: string;
	color?: string;
	hours: number;
	entries: RecordEntry[];
	absences: RecordAbsence[];
}

/** The person's own hours that are one organisation's record, by project. */
export interface Archive {
	organisation: OrganisationCard;
	role: OrgRole;
	joinedAt: string;
	leftAt?: string;
	hours: number;
	projects: ArchiveProject[];
}

// Employment (docs/organisations.md, stages 3 and 4).

/** A team: a name and who is in it — what gives a manager their scope. */
export interface Team {
	id: string;
	name: string;
	memberIds: string[];
}

export interface TeamInput {
	name: string;
	memberIds: string[];
}

export type RequestStatus = "pending" | "approved" | "declined";

/** A day off asked for on a managed assignment, and what became of it. */
export interface AbsenceRequest {
	id: string;
	projectId: string;
	/** The names come with the row: a decider may not list the projects. */
	projectName?: string;
	userId: string;
	memberName?: string;
	date: string;
	type: "vacation" | "sick" | "other";
	halfDay: boolean;
	note?: string;
	status: RequestStatus;
	requestedAt: string;
	decidedAt?: string;
	decidedBy?: string;
	decidedByName?: string;
	comment?: string;
}

export type TimesheetStatus = "submitted" | "approved" | "changes_requested" | "reopened";

/** What approval froze: the month's figures as they stood. */
export interface FrozenMonth {
	worked: number;
	expected: number | null;
	balanceEnd: number | null;
	entries: number;
	absenceDays: number;
	/** The part of `worked` on other projects; absent when none. */
	workedElsewhere?: number;
	/** The contract counts the hours on other projects, whose days lock with the month. */
	countsOtherProjects?: boolean;
}

/** A step in a sheet's history: a state it entered, or the terms changing under an approval. */
export type TimesheetAction = TimesheetStatus | "terms_changed";

export interface TimesheetEvent {
	at: string;
	by: string;
	action: TimesheetAction;
	comment?: string;
}

/** One member's month on one organisation project, submitted and decided. */
export interface Timesheet {
	id: string;
	projectId: string;
	/** As on `AbsenceRequest`: the row names itself. */
	projectName?: string;
	userId: string;
	memberName?: string;
	month: string; // YYYY-MM-01
	status: TimesheetStatus;
	submittedAt: string;
	decidedAt?: string;
	decidedBy?: string;
	decidedByName?: string;
	comment?: string;
	frozen?: FrozenMonth;
	/**
	 * Set while the contract behind an approved month has moved since it was
	 * approved (decision 23). The month is still approved and locked, and
	 * `frozen` is still the record; a decider decides whether to reopen.
	 */
	supersededAt?: string;
	supersededBy?: string;
	supersededByName?: string;
	/** The projects whose own month has hours of this one too, since their contract counts them. */
	countedBy: string[];
	/** All of its hours, not only some of them. */
	countedWhole: boolean;
	/** On one's own approved sheet: the days on other projects that it keeps closed. */
	countedDays: { projectId: string; first: string; last: string }[];
	/** There is a contract on the project, or can be one: a day job's. */
	takesContract: boolean;
	history: TimesheetEvent[];
}

/**
 * That a contract counts the member's hours on all of the organisation's
 * projects, from `fromDay` or, without one, from the contract's first day
 * (docs/organisations.md, decision 39).
 */
export interface ContractReach {
	fromDay?: string; // YYYY-MM-DD
}

/** A contract's balance today, as it counts now and with another choice; null where none is shown. */
export interface ReachBalances {
	current: number | null;
	chosen: number | null;
}

/** The employer's view of one assignment's contract. */
export interface ManagedContract {
	projectId: string;
	userId: string;
	managed: boolean;
	/**
	 * The wire contract as `ApiManagedContractSchema` validated it — the same
	 * shape a project read carries, handed to the project entity's mappers
	 * where it is shown or edited. An entity may not import another, so the
	 * mapping happens on the page.
	 */
	contract: ApiContract | null;
	/** Null counts this project alone; undefined is an API older than the choice. */
	reach?: ContractReach | null;
	/** The person's contract on another project that counts all their hours, and since when. */
	reachTakenBy?: { name: string; fromDay: string };
}

/** A day off the employer gives beside the public holidays. */
export interface CompanyDay {
	date: string; // YYYY-MM-DD
	name: string;
}

/** What everybody on a project has in one year, whose contract the organisation manages. */
export interface CompanyHolidays {
	days: CompanyDay[];
	/** How many people that is, and whom a write reaches. */
	people: number;
	/** The others on the project: with a contract of their own, or without one. */
	leftOut: { name?: string; hasContract: boolean }[];
}

/** One line of the audit log. */
export interface AuditEvent {
	at: string;
	actorUserId?: string;
	/**
	 * Who kind of actor: a member, the system, or the platform's operator —
	 * whose acts the section renders as "by LifePete", since the operator's
	 * id is never in the organisation's log. Absent on an older API, which
	 * reads as it always did.
	 */
	actorKind?: "member" | "system" | "operator";
	event: string;
	subjectUserId?: string;
	projectId?: string;
	details: Record<string, unknown>;
}

/**
 * One entry of the audit log about the caller (`/audit/me`): who acted by
 * name, never by id, and only the details a member may read.
 */
export interface MyAuditEvent {
	at: string;
	event: string;
	actorKind: "member" | "system" | "operator";
	/** The caller acted themselves: joined, submitted, asked for a day off. */
	byYou: boolean;
	/** Another member who acted, by the name they joined under. */
	actorName?: string;
	projectId?: string;
	projectName?: string;
	details: Record<string, unknown>;
}
