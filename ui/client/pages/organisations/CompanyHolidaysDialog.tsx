/**
 * CompanyHolidaysDialog — the same company holidays for everybody on a day-job
 * project whose contract the organisation manages, one year at a time.
 *
 * The rows are the days all of them have. A save sends what was changed here
 * and no more: a day added, renamed or moved, and the dates taken away. So a
 * day only some of them have, or have under another name, stays as it is
 * unless somebody wrote on it. Changes on one year wait while another is
 * looked at, and a save writes the year shown.
 */

import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import type { CompanyDay } from "@/entities/organisation";
import { useCompanyHolidays, useSetCompanyHolidays } from "@/entities/organisation";
import { CompanyDayRow } from "@/entities/project";
import { ApiError, apiFieldErrors, describeError } from "@/shared/api";
import { isWeekdayIso, parseIsoDate, todayIso } from "@/shared/lib";
import { Button, Dialog, YearStepper } from "@/shared/ui";
import { leftOutSentence, peopleCount } from "./companyHolidays";
import { LEAD } from "./styles";

/** A day as its inputs hold it; `was` is the day read, for one that was there. */
interface Row extends CompanyDay {
	key: string;
	was?: CompanyDay;
}

/** A year's rows as edited, and the days they started from. */
interface Draft {
	read: readonly CompanyDay[];
	rows: Row[];
}

type RowErrors = Partial<Record<"date" | "name", string>>;

/** Each row's blocking problems: no name, no date in the year, a date twice. */
function validate(rows: readonly Row[], year: number): Map<string, RowErrors> {
	const errors = new Map<string, RowErrors>();
	const seen = new Set<string>();
	for (const row of rows) {
		const own: RowErrors = {};
		if (!row.name.trim()) own.name = "Name the day";
		if (!parseIsoDate(row.date)) own.date = "Enter a date";
		else if (!row.date.startsWith(`${year}-`)) own.date = `Enter a date in ${year}`;
		else if (seen.has(row.date)) own.date = "Another company holiday is on this day";
		seen.add(row.date);
		if (own.date || own.name) errors.set(row.key, own);
	}
	return errors;
}

/** The rows to write: new, or no longer as they were read. */
function edited(draft: Draft): Row[] {
	return draft.rows.filter((r) => r.date !== r.was?.date || r.name.trim() !== r.was.name);
}

/** The dates read that no row is on any more. */
function removed(draft: Draft): string[] {
	const kept = new Set(draft.rows.map((r) => r.date));
	return draft.read.map((d) => d.date).filter((date) => !kept.has(date));
}

/** Whether a year has anything to write. */
function isDirty(draft: Draft): boolean {
	return edited(draft).length + removed(draft).length > 0;
}

/** An API from before this route: its 404 has the framework's code, not the organisation's. */
function isMissingRoute(err: unknown): boolean {
	return (
		err instanceof ApiError &&
		err.isNotFound() &&
		(err.code === undefined || err.code === "NOT_FOUND")
	);
}

export interface CompanyHolidaysDialogProps {
	organisationId: string;
	projectId: string;
	projectName: string;
	onClose: () => void;
}

export function CompanyHolidaysDialog({
	organisationId,
	projectId,
	projectName,
	onClose,
}: CompanyHolidaysDialogProps) {
	const [year, setYear] = useState(Number(todayIso().slice(0, 4)));
	const [drafts, setDrafts] = useState<ReadonlyMap<number, Draft>>(new Map());
	const [nextKey, setNextKey] = useState(0);
	const [errors, setErrors] = useState<ReadonlyMap<string, RowErrors>>(new Map());
	const [general, setGeneral] = useState<string[]>([]);
	const read = useCompanyHolidays(organisationId, projectId, year);
	const save = useSetCompanyHolidays(organisationId);

	const data = read.data;
	const draft: Draft | undefined =
		drafts.get(year) ??
		(data && {
			read: data.days,
			rows: data.days.map((day) => ({ ...day, key: day.date, was: day })),
		});
	const dirty = draft !== undefined && isDirty(draft);
	const waiting = [...drafts]
		.filter(([y, d]) => y !== year && isDirty(d))
		.map(([y]) => y)
		.sort((a, b) => a - b);
	const leftOut = data ? leftOutSentence(data.leftOut) : null;

	const show = (next: number) => {
		setYear(next);
		setErrors(new Map());
		setGeneral([]);
	};

	const setRows = (rows: Row[]) => {
		if (!draft) return;
		setDrafts(new Map(drafts).set(year, { ...draft, rows }));
		// What was said of the rows was said of the rows as they were.
		setErrors(new Map());
		setGeneral([]);
	};

	const submit = () => {
		if (!draft || !dirty) return;
		const found = validate(draft.rows, year);
		setErrors(found);
		setGeneral([]);
		if (found.size > 0) return;
		const sent = edited(draft);
		save.mutate(
			{
				projectId,
				year,
				days: sent.map((r) => ({ date: r.date, name: r.name.trim() })),
				remove: removed(draft),
			},
			{
				onSuccess: (changed) => {
					toast.success(
						changed === 0
							? "Everybody had these days already"
							: `Company holidays saved for ${peopleCount(changed)}`,
					);
					const rest = new Map(drafts);
					rest.delete(year);
					setDrafts(rest);
					// Another year edited and not saved yet is shown rather than lost.
					if (waiting.length === 0) onClose();
					else show(waiting[0]);
				},
				onError: (err) => {
					// A row's path is `days.N.name`, N its place in what was sent.
					const pinned = new Map<string, RowErrors>();
					const messages: string[] = [];
					for (const [path, message] of Object.entries(apiFieldErrors(err))) {
						const [list, index, leaf] = path.split(".");
						const row = list === "days" ? sent[Number(index)] : undefined;
						if (row && (leaf === "name" || leaf === "date")) {
							pinned.set(row.key, { ...pinned.get(row.key), [leaf]: message });
						} else {
							messages.push(message);
						}
					}
					if (pinned.size === 0 && messages.length === 0) {
						messages.push(describeError(err, "The company holidays could not be saved."));
					}
					setErrors(pinned);
					setGeneral(messages);
				},
			},
		);
	};

	// Closed under a save, the write went on regardless.
	const close = () => {
		if (!save.isPending) onClose();
	};

	return (
		<Dialog
			open
			onClose={close}
			title={`Company holidays on ${projectName}`}
			description="The days off you give everybody on the project beside the public holidays. Whole days only."
			contentClassName="sm:w-full sm:max-w-[460px]"
		>
			<form
				onSubmit={(e) => {
					e.preventDefault();
					submit();
				}}
				noValidate
				className="space-y-3"
			>
				<YearStepper year={year} onChange={show} disabled={save.isPending} />

				{read.error && !draft ? (
					<p className={LEAD} role="alert">
						{isMissingRoute(read.error)
							? "Company holidays for a whole project are not available yet."
							: describeError(read.error, "The company holidays could not be read.")}
					</p>
				) : !data || !draft ? (
					<p className={LEAD}>Loading…</p>
				) : (
					<>
						{data.people > 0 && (
							<>
								<p className={LEAD}>
									{data.people === 1
										? "This is for 1 person, whose contract the organisation manages."
										: `These are the days all ${data.people} people have whose contract the organisation manages. A day only some of them have is not listed, and stays.`}
								</p>
								{draft.rows.length === 0 && <p className={LEAD}>None in {year}.</p>}
								<ul className="flex flex-col">
									{draft.rows.map((row, i) => (
										<CompanyDayRow
											key={row.key}
											position={i + 1}
											day={row}
											errors={errors.get(row.key)}
											note={
												parseIsoDate(row.date) && !isWeekdayIso(row.date)
													? "On a weekend — changes nothing"
													: null
											}
											disabled={save.isPending}
											onChange={(patch) =>
												setRows(draft.rows.map((r) => (r.key === row.key ? { ...r, ...patch } : r)))
											}
											onRemove={() => setRows(draft.rows.filter((r) => r.key !== row.key))}
										/>
									))}
								</ul>
								<Button
									type="button"
									variant="secondary"
									size="sm"
									disabled={save.isPending}
									onClick={() => {
										setRows([...draft.rows, { key: `new-${nextKey}`, date: "", name: "" }]);
										setNextKey(nextKey + 1);
									}}
								>
									<Plus aria-hidden="true" />
									Add a day
								</Button>
							</>
						)}
						{data.people === 0 && (
							<p className={LEAD}>
								There is nobody to give them to: the organisation manages no contract here.
							</p>
						)}
						{leftOut && <p className={LEAD}>{leftOut}</p>}
					</>
				)}

				{general.length > 0 && (
					<div className="text-sm text-destructive-ink space-y-0.5" role="alert">
						{general.map((message) => (
							<p key={message}>{message}</p>
						))}
					</div>
				)}

				{waiting.length > 0 && (
					<p className={LEAD} role="status">
						Not saved yet: your changes for {waiting.join(", ")}.
					</p>
				)}

				<div className="flex justify-end gap-2.5 pt-1">
					<Button
						type="button"
						variant="secondary"
						size="sm"
						onClick={close}
						disabled={save.isPending}
					>
						{dirty || waiting.length > 0 ? "Cancel" : "Close"}
					</Button>
					<Button type="submit" size="sm" disabled={save.isPending || !dirty}>
						{save.isPending
							? "Saving…"
							: data && data.people > 0
								? `Save ${year} for ${peopleCount(data.people)}`
								: "Save"}
					</Button>
				</div>
			</form>
		</Dialog>
	);
}
