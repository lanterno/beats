/**
 * ContractTermFields — the inputs for one contract term: schedule type,
 * the numbers that type needs, the day it takes effect, a note. Shared by
 * ProjectForm (a new day job's first term) and the Contract panel's term
 * dialog on the project page, so a term is described the same way wherever
 * it is typed.
 *
 * Controlled: the host owns the values and the errors. Percentage is a
 * percent here (80) and a fraction on the wire — `termFromForm` converts.
 */

import { BadgeCheck, Clock3, Scale, Target } from "lucide-react";
import { useId } from "react";
import type { ScheduleType } from "../model";
import {
	describeTerm,
	SCHEDULE_TYPE_LABELS,
	type TermFieldErrors,
	type TermFormValues,
	termFromForm,
	termHoursPerDay,
	termHoursPerWeek,
	validateTerm,
} from "../model";

export interface ContractTermFieldsProps {
	values: TermFormValues;
	onChange: (next: TermFormValues) => void;
	errors?: TermFieldErrors;
	/** Label for the effective-from input: "Effective from" on a first term, "Change from" on a later one. */
	dateLabel?: string;
	/** Whether this is the contract's first term, whose date is where the balance starts. */
	startsBalance?: boolean;
	/** Whether to offer the free-text note. Off in the project form, where the section is long already. */
	withNote?: boolean;
	/**
	 * The organisation whose deciders read the note: on its project they read
	 * the whole contract (docs/organisations.md, decisions 1 and 32).
	 */
	noteReader?: string;
	autoFocusField?: keyof TermFormValues;
}

const SCHEDULE_OPTIONS: {
	value: ScheduleType;
	description: string;
	Icon: typeof Target;
}[] = [
	{ value: "full_time", description: "100% of a full-time week", Icon: BadgeCheck },
	{ value: "part_time", description: "A percentage of a full-time week", Icon: Scale },
	{ value: "custom", description: "A fixed number of hours a week", Icon: Clock3 },
	{ value: "objective", description: "No hours owed; a personal goal if you like", Icon: Target },
];

const inputCls =
	"w-full rounded-xl bg-secondary py-2 px-3 text-base text-foreground placeholder:text-muted-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent aria-invalid:ring-2 aria-invalid:ring-destructive/60";
const labelCls =
	"block font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground mb-1.5";
const errorCls = "mt-1 text-xs text-destructive-ink";

export function ContractTermFields({
	values,
	onChange,
	errors = {},
	dateLabel = "Effective from",
	startsBalance = false,
	withNote = false,
	noteReader,
	autoFocusField,
}: ContractTermFieldsProps) {
	const id = useId();
	const set = <K extends keyof TermFormValues>(k: K, v: TermFormValues[K]) =>
		onChange({ ...values, [k]: v });

	// An objective term keeps no balance for the date to start.
	const explainsDate = startsBalance && values.scheduleType !== "objective";
	const dateDescribedBy = [
		errors.effectiveFrom ? `${id}-effective-from-error` : null,
		explainsDate ? `${id}-effective-from-hint` : null,
	].filter((part) => part !== null);

	const timeBased = values.scheduleType === "full_time" || values.scheduleType === "part_time";
	// A live preview of what the numbers add up to, once they are complete.
	const preview = (() => {
		if (values.scheduleType === "objective") return null;
		if (Object.keys(validateTerm(values)).length > 0) return null;
		const term = termFromForm(values);
		const weekly = termHoursPerWeek(term);
		const daily = termHoursPerDay(term);
		if (weekly == null || daily == null) return null;
		return `${describeTerm(term)} · ${daily} h/day`;
	})();

	return (
		<div className="space-y-3">
			<fieldset>
				<legend id={`${id}-schedule`} className={labelCls}>
					Schedule
				</legend>
				<div
					className="grid grid-cols-1 sm:grid-cols-2 gap-2"
					role="radiogroup"
					aria-labelledby={`${id}-schedule`}
					aria-describedby={errors.scheduleType ? `${id}-schedule-error` : undefined}
				>
					{SCHEDULE_OPTIONS.map(({ value, description, Icon }) => {
						const selected = values.scheduleType === value;
						return (
							<label
								key={value}
								className={`flex items-start gap-2 rounded-2xl min-h-12 px-3 py-2 cursor-pointer transition-colors ${
									selected ? "bg-sidebar-accent" : "bg-secondary hover:bg-sidebar-accent/60"
								}`}
							>
								<input
									type="radio"
									name={`${id}-schedule-type`}
									value={value}
									checked={selected}
									onChange={() => set("scheduleType", value)}
									autoFocus={autoFocusField === "scheduleType" && selected}
									className="mt-1 shrink-0"
								/>
								<div className="flex-1 min-w-0">
									<div className="flex items-center gap-1.5 text-sm font-medium text-foreground">
										<Icon className="w-3.5 h-3.5" aria-hidden="true" />
										{SCHEDULE_TYPE_LABELS[value]}
									</div>
									<p className="text-[11px] text-muted-foreground mt-0.5">{description}</p>
								</div>
							</label>
						);
					})}
				</div>
				{errors.scheduleType && (
					<p id={`${id}-schedule-error`} className={errorCls}>
						{errors.scheduleType}
					</p>
				)}
			</fieldset>

			{timeBased && (
				<div className="grid grid-cols-2 gap-3">
					<div>
						<label htmlFor={`${id}-full-time-hours`} className={labelCls}>
							Full-time week (hours)
						</label>
						<input
							id={`${id}-full-time-hours`}
							type="number"
							min="0.5"
							step="0.5"
							inputMode="decimal"
							value={values.fullTimeHours}
							onChange={(e) => set("fullTimeHours", e.target.value)}
							autoFocus={autoFocusField === "fullTimeHours"}
							placeholder="e.g. 42"
							aria-invalid={errors.fullTimeHours ? true : undefined}
							aria-describedby={errors.fullTimeHours ? `${id}-full-time-hours-error` : undefined}
							className={inputCls}
						/>
						{errors.fullTimeHours && (
							<p id={`${id}-full-time-hours-error`} className={errorCls}>
								{errors.fullTimeHours}
							</p>
						)}
					</div>
					{values.scheduleType === "part_time" && (
						<div>
							<label htmlFor={`${id}-percentage`} className={labelCls}>
								Percentage
							</label>
							<div className="relative">
								<input
									id={`${id}-percentage`}
									type="number"
									min="1"
									max="99"
									step="0.5"
									inputMode="decimal"
									value={values.percentage}
									onChange={(e) => set("percentage", e.target.value)}
									autoFocus={autoFocusField === "percentage"}
									placeholder="e.g. 80"
									aria-invalid={errors.percentage ? true : undefined}
									aria-describedby={errors.percentage ? `${id}-percentage-error` : undefined}
									className={`${inputCls} pr-8`}
								/>
								<span
									className="absolute right-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground"
									aria-hidden="true"
								>
									%
								</span>
							</div>
							{errors.percentage && (
								<p id={`${id}-percentage-error`} className={errorCls}>
									{errors.percentage}
								</p>
							)}
						</div>
					)}
				</div>
			)}

			{values.scheduleType === "custom" && (
				<div>
					<label htmlFor={`${id}-weekly-hours`} className={labelCls}>
						Hours per week
					</label>
					<input
						id={`${id}-weekly-hours`}
						type="number"
						min="0"
						step="0.5"
						inputMode="decimal"
						value={values.weeklyHours}
						onChange={(e) => set("weeklyHours", e.target.value)}
						autoFocus={autoFocusField === "weeklyHours"}
						placeholder="e.g. 32"
						aria-invalid={errors.weeklyHours ? true : undefined}
						aria-describedby={errors.weeklyHours ? `${id}-weekly-hours-error` : undefined}
						className={inputCls}
					/>
					{errors.weeklyHours && (
						<p id={`${id}-weekly-hours-error`} className={errorCls}>
							{errors.weeklyHours}
						</p>
					)}
				</div>
			)}

			{preview && (
				<p className="text-xs text-muted-foreground tabular-nums" aria-live="polite">
					{preview}
				</p>
			)}
			{/* docs/work-contracts.md, decision 3: no working pattern is asked for. */}
			{values.scheduleType === "part_time" && (
				<p className="text-xs text-muted-foreground">
					A day counts as a fifth of the week, whichever days are worked.
				</p>
			)}

			<div>
				<label htmlFor={`${id}-effective-from`} className={labelCls}>
					{dateLabel}
				</label>
				<input
					id={`${id}-effective-from`}
					type="date"
					value={values.effectiveFrom}
					onChange={(e) => set("effectiveFrom", e.target.value)}
					autoFocus={autoFocusField === "effectiveFrom"}
					required
					aria-invalid={errors.effectiveFrom ? true : undefined}
					aria-describedby={dateDescribedBy.length > 0 ? dateDescribedBy.join(" ") : undefined}
					className={inputCls}
				/>
				{errors.effectiveFrom && (
					<p id={`${id}-effective-from-error`} className={errorCls}>
						{errors.effectiveFrom}
					</p>
				)}
				{explainsDate && (
					// Read by an employer too, in the managed contract's dialogs.
					<p id={`${id}-effective-from-hint`} className="mt-1 text-xs text-muted-foreground">
						The day the balance starts, not the day of hiring. Every working day from here is owed;
						hours from before go in Opening balance.
					</p>
				)}
			</div>

			{withNote && (
				<div>
					<label htmlFor={`${id}-note`} className={labelCls}>
						Note (optional)
					</label>
					<input
						id={`${id}-note`}
						value={values.note}
						onChange={(e) => set("note", e.target.value)}
						placeholder="e.g. Went to 80% after parental leave"
						aria-describedby={noteReader ? `${id}-note-reader` : undefined}
						className={inputCls}
					/>
					{noteReader && (
						<p
							id={`${id}-note-reader`}
							className="mt-1 text-[10.5px] font-medium text-muted-foreground"
						>
							{noteReader} can read this note
						</p>
					)}
				</div>
			)}
		</div>
	);
}
