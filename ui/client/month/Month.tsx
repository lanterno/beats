import { Fragment, useState } from "react";
import { clock, length, TimesFields } from "./fields";
import {
	closes,
	confirm,
	type Day,
	daysOf,
	holidayOn,
	mondayOf,
	owed,
	owesOn,
	planned,
	type Settings,
	type Sheet,
	setDay,
	waiting,
	weekday,
	worked,
} from "./model";
import type { Language, Words } from "./words";

interface Props {
	sheet: Sheet;
	settings: Settings;
	month: string;
	today: string;
	language: Language;
	words: Words;
	onChange: (sheet: Sheet) => void;
}

/** ISO 8601's number of the week that begins on `monday`: its Thursday's. */
function weekNumber(monday: string): number {
	const thursday = new Date(Date.parse(monday) + 3 * 86_400_000);
	const january = Date.UTC(thursday.getUTCFullYear(), 0, 1);
	return Math.floor((thursday.getTime() - january) / (7 * 86_400_000)) + 1;
}

/** The month as a table, a row a day, each of which opens. */
export function Month({ sheet, settings, month, today, language, words, onChange }: Props) {
	const [open, setOpen] = useState<string | null>(null);
	const dates = daysOf(month);
	const balance = closes(sheet, month);
	return (
		<table>
			<thead>
				<tr>
					<th scope="col">{words.day}</th>
					<th scope="col">{words.start}</th>
					<th scope="col">{words.end}</th>
					<th scope="col" className="wide">
						{words.breaks}
					</th>
					<th scope="col">{words.worked}</th>
					<th scope="col" className="wide">
						{words.owed}
					</th>
					<th scope="col" className="wide">
						{words.difference}
					</th>
					<th scope="col">{words.balance}</th>
				</tr>
			</thead>
			<tbody>
				{dates.map((date) => {
					const monday = mondayOf(date);
					const wait = waiting(sheet, monday, today);
					const closesWeek = weekday(date) === 6 || date === dates[dates.length - 1];
					return (
						<Fragment key={date}>
							<Row
								date={date}
								day={sheet.days[date]}
								settings={settings}
								balance={balance[date] ?? 0}
								language={language}
								words={words}
								open={open === date}
								onOpen={() => setOpen(open === date ? null : date)}
							/>
							{open === date && (
								<tr className="editor screen">
									<td colSpan={8}>
										<DayEditor
											date={date}
											day={sheet.days[date]}
											settings={settings}
											words={words}
											onChange={(day) => onChange(setDay(sheet, date, day))}
											onDone={() => setOpen(null)}
										/>
									</td>
								</tr>
							)}
							{closesWeek && (
								<tr className="week screen">
									<td colSpan={8}>
										<div>
											<span className="soft">{words.week(weekNumber(monday))}</span>
											{wait.length > 0 && (
												<button
													type="button"
													aria-label={`${words.confirmWeek}: ${words.week(weekNumber(monday))}`}
													onClick={() => onChange(confirm(sheet, wait))}
												>
													{words.confirmWeek}
												</button>
											)}
										</div>
									</td>
								</tr>
							)}
						</Fragment>
					);
				})}
			</tbody>
		</table>
	);
}

interface RowProps {
	date: string;
	day: Day | undefined;
	settings: Settings;
	balance: number;
	language: Language;
	words: Words;
	open: boolean;
	onOpen: () => void;
}

function Row({ date, day, settings, balance, language, words, open, onOpen }: RowProps) {
	const shown = day ?? planned(settings, date);
	const { times, off } = shown;
	const only = !day && owesOn(settings, date);
	const holiday = holidayOn(settings.canton, date)?.[language === "de" ? 1 : 0];
	const at = new Date(date);
	const said = (options: Intl.DateTimeFormatOptions) =>
		at.toLocaleDateString(words.locale, { ...options, timeZone: "UTC" });
	const notes = [
		holiday,
		off && (shown.half ? words.halfOff(words.off[off]) : words.off[off]),
		only && words.plannedNote,
	].filter(Boolean);
	const due = owed(settings, date, shown);
	const done = worked(shown);
	const kind = only ? "planned" : weekday(date) > 4 || holiday ? "free" : undefined;
	return (
		<tr className={kind}>
			<th scope="row">
				<button
					type="button"
					aria-expanded={open}
					aria-label={words.edit(said({ weekday: "long", day: "numeric", month: "long" }))}
					onClick={onOpen}
				>
					<span className="date">
						{said({ weekday: "short" })} {at.getUTCDate()}
					</span>
					{notes.length > 0 && <small>{notes.join(" · ")}</small>}
				</button>
			</th>
			<td>{times && clock(times.start)}</td>
			<td>{times && clock(times.end)}</td>
			<td className="wide">
				{times?.breaks.map(([from, to]) => `${clock(from)}–${clock(to)}`).join(", ")}
			</td>
			<td>{times && length(done)}</td>
			<td className="wide">{due > 0 && length(due)}</td>
			<td className="wide">{day && (done > 0 || due > 0) && length(done - due, true)}</td>
			<td>{day && length(balance, true)}</td>
		</tr>
	);
}

interface EditorProps {
	date: string;
	day: Day | undefined;
	settings: Settings;
	words: Words;
	onChange: (day: Day | null) => void;
	onDone: () => void;
}

/** What a day was. Every press is kept at once, and is the day's confirmation. */
function DayEditor({ date, day, settings, words, onChange, onDone }: EditorProps) {
	const shown = day ?? planned(settings, date);
	const usual = shown.times ?? settings.usual;
	const kind = shown.off ?? (shown.times ? "worked" : "none");
	const kinds = owesOn(settings, date)
		? (["worked", "none", "vacation", "sick", "other"] as const)
		: (["worked", "none"] as const);
	const choose = (next: (typeof kinds)[number]) => {
		if (next === "worked") onChange({ times: usual });
		else if (next === "none") onChange({ times: null });
		else onChange({ times: shown.half ? usual : null, off: next, half: shown.half });
	};
	const halve = () => {
		if (shown.half) return onChange({ ...shown, times: null, half: false });
		// The morning, up to the first break.
		const until = settings.usual.breaks[0]?.[0] ?? settings.usual.end;
		onChange({
			...shown,
			times: { start: settings.usual.start, end: until, breaks: [] },
			half: true,
		});
	};
	return (
		<div className="day">
			<div className="pills">
				{kinds.map((one) => (
					<button
						key={one}
						type="button"
						aria-pressed={!!day && kind === one}
						onClick={() => choose(one)}
					>
						{words.kinds[one]}
					</button>
				))}
				{shown.off && (
					<button type="button" aria-pressed={shown.half ?? false} onClick={halve}>
						{words.half}
					</button>
				)}
			</div>
			{shown.times && (
				<TimesFields
					times={shown.times}
					words={words}
					onChange={(times) => onChange({ ...shown, times })}
				/>
			)}
			<div className="buttons">
				{!day && owesOn(settings, date) && (
					<button
						type="button"
						className="primary"
						onClick={() => {
							onChange(shown);
							onDone();
						}}
					>
						{words.asPlanned}
					</button>
				)}
				{day && (
					<button type="button" onClick={() => onChange(null)}>
						{words.unconfirm}
					</button>
				)}
				<button type="button" onClick={onDone}>
					{words.done}
				</button>
			</div>
		</div>
	);
}
