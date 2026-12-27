/**
 * Project Mappers
 * Convert between API types and domain types.
 */
import type {
	ApiContract,
	ApiContractDay,
	ApiContractTerm,
	ApiContractWeek,
	ApiGoalOverride,
	ApiLedger,
	ApiLedgerAdjustment,
	ApiLedgerNote,
	ApiLedgerWeek,
	ApiProject,
	ApiProjectOrganisation,
	ApiVacationEntitlement,
	ApiVacationYear,
} from "@/shared/api";
import { parseUtcIso, toIsoDate } from "@/shared/lib";
import { assignColor } from "./colors";
import type {
	Contract,
	ContractDay,
	ContractTerm,
	ContractWeek,
	CountedBy,
	GoalOverride,
	Ledger,
	LedgerAdjustment,
	LedgerNote,
	LedgerWeek,
	Project,
	VacationEntitlement,
	VacationYear,
} from "./types";

export function toProject(apiProject: ApiProject): Project {
	const id = apiProject.id || "";
	return {
		id,
		name: apiProject.name,
		description: apiProject.description ?? undefined,
		color: apiProject.color || assignColor(id),
		archived: apiProject.archived ?? false,
		weeklyGoal: apiProject.weekly_goal ?? undefined,
		goalType: apiProject.goal_type ?? "target",
		goalOverrides: (apiProject.goal_overrides ?? []).map(toGoalOverride),
		githubRepo: apiProject.github_repo ?? undefined,
		category: apiProject.category ?? undefined,
		autostartRepos: apiProject.autostart_repos ?? [],
		kind: apiProject.kind ?? "side_project",
		// A contract only means something on a day job; the API never stores
		// one elsewhere, and reading one here would let the UI show it.
		contract:
			apiProject.kind === "day_job" && apiProject.contract
				? toContract(apiProject.contract)
				: undefined,
		organisation: apiProject.organisation
			? {
					id: apiProject.organisation.id,
					name: apiProject.organisation.name,
					logoUrl: apiProject.organisation.logo_url ?? undefined,
					sharedFrom: apiProject.organisation.shared_from,
					privateBefore: toPrivateBefore(apiProject.organisation),
					privateBeforeAt: apiProject.organisation.private_before ?? undefined,
					contractManaged: apiProject.organisation.contract_managed ?? false,
					reach: apiProject.organisation.reach
						? { fromDay: apiProject.organisation.reach.from_day ?? undefined }
						: undefined,
					countedBy: toCountedBy(apiProject.organisation),
				}
			: undefined,
	};
}

/** The day, or the instant's own where only that is stored, as the API falls back too. */
function toPrivateBefore(api: ApiProjectOrganisation): string | undefined {
	if (!api.private_before) return undefined;
	return api.private_before_day ?? toIsoDate(parseUtcIso(api.private_before));
}

function toCountedBy(api: ApiProjectOrganisation): CountedBy | undefined {
	const by = api.counted_by;
	if (!by) return undefined;
	const kept = toPrivateBefore(api);
	return {
		projectId: by.project_id,
		name: by.name,
		fromDay: by.from_day,
		keptBefore: kept && kept > by.from_day ? kept : undefined,
		assigned: by.assigned ?? true,
	};
}

export function toApiProject(project: Project): ApiProject {
	return {
		id: project.id,
		name: project.name,
		description: project.description ?? null,
		color: project.color ?? null,
		archived: project.archived,
		weekly_goal: project.weeklyGoal ?? null,
		goal_type: project.goalType ?? "target",
		goal_overrides: (project.goalOverrides ?? []).map(toApiGoalOverride),
		github_repo: project.githubRepo ?? null,
		category: project.category ?? null,
		autostart_repos: project.autostartRepos ?? [],
		kind: project.kind,
		contract:
			project.kind === "day_job" && project.contract ? toApiContract(project.contract) : null,
	};
}

function toContractTerm(api: ApiContractTerm): ContractTerm {
	return {
		effectiveFrom: api.effective_from,
		scheduleType: api.schedule_type,
		fullTimeHours: api.full_time_hours ?? undefined,
		percentage: api.percentage ?? undefined,
		weeklyHours: api.weekly_hours ?? undefined,
		note: api.note ?? undefined,
	};
}

function toApiContractTerm(term: ContractTerm): ApiContractTerm {
	return {
		effective_from: term.effectiveFrom,
		schedule_type: term.scheduleType,
		full_time_hours: term.fullTimeHours ?? null,
		percentage: term.percentage ?? null,
		weekly_hours: term.weeklyHours ?? null,
		note: term.note ?? null,
	};
}

/**
 * Wire → domain. Exported for the one caller outside a project read: the
 * employer's managed-contract dialog, which holds an assignment's contract
 * from the organisation's route rather than from a project.
 */
export function toContract(api: ApiContract): Contract {
	return {
		terms: api.terms.map(toContractTerm),
		holidayCountry: api.holiday_country ?? undefined,
		holidaySubdivision: api.holiday_subdivision ?? undefined,
		openingBalanceHours: api.opening_balance_hours ?? 0,
		endedOn: api.ended_on ?? undefined,
		companyHolidays: api.company_holidays.map((h) => ({ date: h.date, name: h.name })),
		holidaysNotGiven: [...api.holidays_not_given],
		vacation: api.vacation ? toVacationEntitlement(api.vacation) : undefined,
	};
}

function toVacationEntitlement(api: ApiVacationEntitlement): VacationEntitlement {
	return {
		daysPerYear: api.days_per_year,
		carryOver: api.carry_over,
		carryOverMaxDays: api.carry_over_max_days ?? undefined,
		openingOn: api.opening_on,
		openingDays: api.opening_days,
	};
}

function toApiVacationEntitlement(vacation: VacationEntitlement): ApiVacationEntitlement {
	return {
		days_per_year: vacation.daysPerYear,
		carry_over: vacation.carryOver,
		carry_over_max_days:
			vacation.carryOver === "capped" ? (vacation.carryOverMaxDays ?? null) : null,
		opening_on: vacation.openingOn,
		opening_days: vacation.openingDays,
	};
}

/**
 * Domain → wire for every contract write. Both holiday lists and the
 * vacation entitlement are always sent — the entitlement as null when there
 * is none: every term edit rebuilds the contract through here, and a field
 * dropped on the way would be kept by today's API but cleared by any write
 * that sent it empty, so this SPA never leans on the keep-unsent rule.
 */
export function toApiContract(contract: Contract): ApiContract {
	return {
		terms: contract.terms.map(toApiContractTerm),
		holiday_country: contract.holidayCountry ?? null,
		holiday_subdivision: contract.holidaySubdivision ?? null,
		opening_balance_hours: contract.openingBalanceHours,
		ended_on: contract.endedOn ?? null,
		company_holidays: contract.companyHolidays.map((h) => ({ date: h.date, name: h.name })),
		holidays_not_given: [...contract.holidaysNotGiven],
		vacation: contract.vacation ? toApiVacationEntitlement(contract.vacation) : null,
	};
}

export function toVacationYear(api: ApiVacationYear): VacationYear {
	return {
		year: api.year,
		accrued: api.accrued,
		carriedIn: api.carried_in,
		available: api.available,
		booked: api.booked,
		remaining: api.remaining,
	};
}

function toContractDay(api: ApiContractDay): ContractDay {
	return {
		date: api.date,
		expected: api.expected,
		worked: api.worked,
		workedElsewhere: api.worked_elsewhere || undefined,
		holiday: api.holiday ?? undefined,
		absence: api.absence
			? {
					type: api.absence.type,
					halfDay: api.absence.half_day,
					note: api.absence.note ?? undefined,
				}
			: undefined,
	};
}

/** The wire's nulls become undefined; the meaning (no expectation, not 0) is kept. */
export function toContractWeek(api: ApiContractWeek): ContractWeek {
	return {
		weekOf: api.week_of,
		expected: api.expected ?? undefined,
		worked: api.worked,
		workedElsewhere: api.worked_elsewhere || undefined,
		remaining: api.remaining ?? undefined,
		balance: api.balance ?? undefined,
		balanceAsOf: api.balance_as_of ?? undefined,
		balanceOpening: api.balance_opening ?? undefined,
		balanceWorked: api.balance_worked ?? undefined,
		balanceExpectedThrough: api.balance_expected_through ?? undefined,
		balanceAdjusted: api.balance_adjusted ?? undefined,
		days: api.days.map(toContractDay),
	};
}

function toLedgerNote(api: ApiLedgerNote): LedgerNote {
	return {
		date: api.date,
		kind: api.kind,
		halfDay: api.half_day ?? false,
		name: api.name ?? undefined,
	};
}

function toLedgerAdjustment(api: ApiLedgerAdjustment): LedgerAdjustment {
	return {
		id: api.id,
		date: api.date,
		kind: api.kind,
		hours: api.hours,
		note: api.note ?? undefined,
		applied: api.applied,
	};
}

function toLedgerWeek(api: ApiLedgerWeek): LedgerWeek {
	return {
		weekOf: api.week_of,
		worked: api.worked,
		days: api.days,
		effectiveGoal: api.effective_goal,
		effectiveGoalType: api.effective_goal_type,
		effectiveGoalOverridden: api.effective_goal_overridden,
		contractExpected: api.contract_expected,
		contractWorked: api.contract_worked ?? undefined,
		contractDays: api.contract_days ?? undefined,
		balanceEnd: api.balance_end,
		balanceMoved: api.balance_moved,
		notes: api.notes.map(toLedgerNote),
		adjustments: api.adjustments.map(toLedgerAdjustment),
	};
}

/** The ledger's nulls are figures (see LedgerWeek), so they are kept as null. */
export function toLedger(api: ApiLedger): Ledger {
	return {
		since: api.since,
		totals: api.totals,
		endedBalance: api.ended_balance,
		firstWeek: api.first_week ?? undefined,
		weeks: api.weeks.map(toLedgerWeek),
	};
}

function toGoalOverride(api: ApiGoalOverride): GoalOverride {
	return {
		weekOf: api.week_of ?? undefined,
		effectiveFrom: api.effective_from ?? undefined,
		weeklyGoal: api.weekly_goal,
		goalType: api.goal_type ?? undefined,
		note: api.note ?? undefined,
	};
}

function toApiGoalOverride(o: GoalOverride): ApiGoalOverride {
	return {
		week_of: o.weekOf ?? null,
		effective_from: o.effectiveFrom ?? null,
		weekly_goal: o.weeklyGoal,
		goal_type: o.goalType ?? null,
		note: o.note ?? null,
	};
}
