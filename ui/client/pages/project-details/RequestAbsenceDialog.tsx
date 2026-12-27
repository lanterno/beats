/**
 * RequestAbsenceDialog — asking for a day off on a managed assignment
 * (docs/organisations.md, stage 3). The contract is the organisation's to
 * write, so the member does not book: they ask, and a decider approves the
 * request into a real absence. A day or a range, one request a weekday that is no
 * holiday, the same type wording as the booking dialog, a half-day, and a note only its deciders read — the organisation's
 * record never shows it, and the dialog says so.
 */

import { useId, useState } from "react";
import { toast } from "sonner";
import { ABSENCE_TYPE_LABELS, type AbsenceType } from "@/entities/absence";
import { useAbsenceRequests, useRequestAbsence } from "@/entities/organisation";
import { type Contract, termOn, useProjectHolidays } from "@/entities/project";
import { describeError } from "@/shared/api";
import { addIsoDays, cn, isWeekdayIso, parseIsoDate } from "@/shared/lib";
import { Button, Dialog } from "@/shared/ui";
import { LABEL } from "./styles";

export interface RequestAbsenceDialogProps {
	organisationId: string;
	projectId: string;
	/** For the term the first day falls under. */
	contract?: Contract;
	/** The day the request opens on. */
	defaultDate: string;
	onClose: () => void;
	/** Where focus goes on close when the control that opened the dialog has gone. */
	returnFocus?: () => HTMLElement | null | undefined;
}

const TYPES: AbsenceType[] = ["vacation", "sick", "other"];

/** Longer than a quarter is a typo in the date, or a talk to have first. */
const MAX_DAYS = 92;

const FIELD =
	"w-full bg-secondary border-0 rounded-xl text-foreground px-3 py-2 text-[13.5px] font-mono font-bold focus:outline-hidden focus:ring-[3px] focus:ring-accent";

export function RequestAbsenceDialog({
	organisationId,
	projectId,
	contract,
	defaultDate,
	onClose,
	returnFocus,
}: RequestAbsenceDialogProps) {
	const id = useId();
	const [date, setDate] = useState(defaultDate);
	const [through, setThrough] = useState(defaultDate);
	const [type, setType] = useState<AbsenceType>("vacation");
	const [halfDay, setHalfDay] = useState(false);
	const [note, setNote] = useState("");
	const [error, setError] = useState<string | null>(null);
	const request = useRequestAbsence(organisationId);

	const yearOf = (iso: string) => (parseIsoDate(iso) ?? new Date()).getFullYear();
	const first = useProjectHolidays(projectId, yearOf(date));
	const last = useProjectHolidays(projectId, yearOf(through));
	const holidays = new Set([...(first.data ?? []), ...(last.data ?? [])].map((h) => h.date));

	// A day already waiting is not asked for twice: a refusal midway through a
	// range leaves the days before it asked.
	const waiting = new Set(
		(useAbsenceRequests(organisationId).data ?? [])
			.filter((r) => r.projectId === projectId && r.status === "pending")
			.map((r) => r.date),
	);

	// One day is asked for as it is, a Saturday too; a range is its working days.
	const range: string[] = [];
	if (parseIsoDate(date) && parseIsoDate(through)) {
		for (let d = date; d <= through && range.length <= MAX_DAYS; d = addIsoDays(d, 1)) {
			range.push(d);
		}
	}
	const working =
		range.length === 1 ? range : range.filter((d) => isWeekdayIso(d) && !holidays.has(d));
	const dates = working.filter((d) => !waiting.has(d));

	const partTime = contract !== undefined && termOn(contract, date)?.scheduleType === "part_time";

	const submit = () => {
		if (range.length === 0) {
			setError("Enter the first day, and a last one on or after it.");
			return;
		}
		if (range.length > MAX_DAYS) {
			setError(`Ask for ${MAX_DAYS} days at most at once.`);
			return;
		}
		if (dates.length === 0) {
			setError(
				working.length > 0
					? "You have asked for that already."
					: "No working day in there: weekends and holidays are off already.",
			);
			return;
		}
		setError(null);
		request.mutate(
			{ projectId, dates, type, halfDay, note: note.trim() || undefined },
			{
				onSuccess: () => {
					toast.success("Time off requested");
					onClose();
				},
				// A 409 (CONTRACT_MANAGED, PERIOD_APPROVED, …) in the API's words.
				onError: (err) => setError(describeError(err, "Failed to request time off")),
			},
		);
	};

	return (
		<Dialog
			open
			onClose={onClose}
			returnFocus={returnFocus}
			title="Ask for time off"
			description="The contract is managed: a decider approves the request into a booked day."
			contentClassName="sm:w-full sm:max-w-[420px]"
		>
			<form
				onSubmit={(e) => {
					e.preventDefault();
					submit();
				}}
				noValidate
			>
				<fieldset className="min-w-0 border-0 p-0 m-0">
					<legend className={cn(LABEL, "mb-[5px]")}>Type</legend>
					<div className="inline-flex gap-1 p-1 rounded-full bg-secondary">
						{TYPES.map((t) => (
							<button
								key={t}
								type="button"
								aria-pressed={type === t}
								onClick={() => setType(t)}
								className={cn(
									"px-[13px] py-[5px] rounded-full text-[12.5px] font-bold transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
									type === t ? "bg-accent text-accent-foreground" : "text-muted-foreground",
								)}
							>
								{ABSENCE_TYPE_LABELS[t]}
							</button>
						))}
					</div>
				</fieldset>

				<div className="mt-3 grid grid-cols-2 gap-3">
					<div className="min-w-0">
						<label htmlFor={`${id}-date`} className={cn(LABEL, "block mb-[5px]")}>
							From
						</label>
						<input
							id={`${id}-date`}
							type="date"
							value={date}
							onChange={(e) => {
								const day = e.target.value;
								// The last day follows until it is set apart from the first.
								if (through === date || through < day) setThrough(day);
								setDate(day);
							}}
							className={FIELD}
						/>
					</div>
					<div className="min-w-0">
						<label htmlFor={`${id}-through`} className={cn(LABEL, "block mb-[5px]")}>
							Through
						</label>
						<input
							id={`${id}-through`}
							type="date"
							value={through}
							min={date}
							onChange={(e) => setThrough(e.target.value)}
							className={FIELD}
						/>
					</div>
				</div>
				{range.length > 1 && range.length <= MAX_DAYS && (
					<p className="mt-1.5 text-xs text-muted-foreground font-medium">
						{dates.length === 1 ? "1 day" : `${dates.length} days`}; weekends and holidays are
						skipped.
					</p>
				)}
				{/* A day is a fifth of the week whichever are worked (docs/work-contracts.md, decision 3). */}
				{partTime && (
					<p className="mt-1.5 text-xs text-muted-foreground font-medium leading-normal">
						A whole week off is all five weekdays, the ones you don't work included.
					</p>
				)}

				<label className="flex items-center gap-2 text-[13px] text-foreground mt-3.5 font-medium">
					<input
						type="checkbox"
						checked={halfDay}
						onChange={(e) => setHalfDay(e.target.checked)}
						className="accent-[hsl(var(--accent))]"
					/>
					Half day
				</label>

				<div className="mt-3">
					<label htmlFor={`${id}-note`} className={cn(LABEL, "block mb-[5px]")}>
						Note
					</label>
					<input
						id={`${id}-note`}
						type="text"
						value={note}
						onChange={(e) => setNote(e.target.value)}
						placeholder="optional"
						className={cn(FIELD, "font-body font-medium")}
					/>
					<p className="mt-1.5 text-xs text-muted-foreground font-medium leading-normal">
						Whoever decides it reads this note: an owner, an admin or your team's manager. The
						organisation's record never shows it.
					</p>
				</div>

				{error && (
					<p role="alert" className="mt-2.5 text-[12.5px] text-destructive-ink">
						{error}
					</p>
				)}

				<div className="flex justify-end gap-2.5 mt-[18px]">
					<Button
						type="button"
						variant="secondary"
						size="sm"
						onClick={onClose}
						disabled={request.isPending}
					>
						Cancel
					</Button>
					<Button
						type="submit"
						size="sm"
						disabled={request.isPending || first.isLoading || last.isLoading}
					>
						{request.isPending ? "Asking…" : "Ask"}
					</Button>
				</div>
			</form>
		</Dialog>
	);
}
