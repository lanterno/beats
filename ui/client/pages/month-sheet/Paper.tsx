/**
 * Paper — one person's month on one project, as it is printed: black on white
 * in either hour of the day, since it leaves the app. Every figure is the
 * API's, the one the CSV carries.
 */
import { monthTitle } from "@/entities/billing";
import {
	dayOffText,
	hoursCell,
	type MonthSheet,
	minuteIn,
	type SheetDay,
	signedHours,
} from "@/entities/month-sheet";
import { APP_NAME, HOSTED_WEB } from "@/shared/config";
import { cn, formatDateOnly, parseIsoDate } from "@/shared/lib";
import { Scroller } from "@/shared/ui";

const TH = "px-1.5 py-1 text-left align-bottom font-bold";
const TD = "px-1.5 py-[3px] align-top print:py-[2px]";
const NUMBER = "text-right font-mono whitespace-nowrap";

function dayName(iso: string): string {
	const day = parseIsoDate(iso);
	return day ? `${day.toLocaleDateString("en-GB", { weekday: "short" })} ${day.getDate()}` : iso;
}

function Row({ day, timezone }: { day: SheetDay; timezone: string }) {
	const weekend = [0, 6].includes(parseIsoDate(day.date)?.getDay() ?? 1);
	const at = (instant: string) => minuteIn(timezone, instant);
	return (
		<tr
			className={cn("border-b border-neutral-300 break-inside-avoid", weekend && "bg-neutral-100")}
		>
			<th scope="row" className={cn(TD, "text-left font-medium whitespace-nowrap")}>
				{dayName(day.date)}
			</th>
			<td className={cn(TD, "font-mono")}>{day.first_start && at(day.first_start)}</td>
			<td className={cn(TD, "font-mono")}>
				{day.running ? "running" : day.last_end && at(day.last_end)}
			</td>
			<td className={cn(TD, "font-mono")}>
				{day.breaks.map((b) => `${at(b.start)}–${at(b.end)}`).join(", ")}
			</td>
			<td className={TD}>{dayOffText(day)}</td>
			<td className={cn(TD, NUMBER)}>{hoursCell(day.expected)}</td>
			<td className={cn(TD, NUMBER)}>{hoursCell(day.worked)}</td>
			<td className={cn(TD, NUMBER)}>{signedHours(day.adjusted)}</td>
			<td className={cn(TD, NUMBER)}>{signedHours(day.balance)}</td>
		</tr>
	);
}

/** That hours of this sheet are on another contract's sheet too, or an employer pays both. */
function countedToo({ counted_by, worked }: MonthSheet): string {
	return counted_by
		.map(({ name, hours }) => {
			const which = hours < worked ? `${hoursCell(hours)} of these hours are` : "These hours are";
			return `${which} counted in the contract on ${name}, and are on its sheet too. `;
		})
		.join("");
}

export function Paper({
	sheet,
	person,
	madeWith,
}: {
	sheet: MonthSheet;
	person: string;
	madeWith: boolean;
}) {
	const title = `${person}, ${sheet.project}, ${monthTitle(sheet.month)}`;
	// Without this line the total and the balance seem not to add up.
	const elsewhere = sheet.counted_by.reduce((sum, { hours }) => sum + hours, 0);
	const countsHere =
		sheet.carried_forward !== null && elsewhere > 0 && elsewhere < sheet.worked
			? sheet.worked - elsewhere
			: undefined;
	const facts = [
		["Person", person],
		["Project", sheet.project],
		...(sheet.organisation ? [["Organisation", sheet.organisation]] : []),
		["Days", `${formatDateOnly(sheet.first)} to ${formatDateOnly(sheet.last)}`],
	];
	return (
		<article
			aria-label={title}
			className="rounded-lg bg-white p-6 text-[12px] leading-snug text-black shadow-soft sm:p-8 print:rounded-none print:p-0 print:text-[8.5pt] print:shadow-none print:not-last:break-after-page"
		>
			<h2 className="font-heading text-xl font-extrabold">{monthTitle(sheet.month)}</h2>
			<dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5">
				{facts.map(([label, value]) => (
					<div key={label} className="contents">
						<dt className="text-neutral-600">{label}</dt>
						<dd className="font-medium">{value}</dd>
					</div>
				))}
			</dl>
			<Scroller
				label={`The days of ${monthTitle(sheet.month)}`}
				className="mt-4 print:mt-2 print:overflow-visible"
			>
				<table className="w-full min-w-[44rem] border-collapse print:min-w-0">
					<thead>
						<tr className="border-b-2 border-black">
							<th className={TH}>Day</th>
							<th className={TH}>Start</th>
							<th className={TH}>End</th>
							<th className={TH}>Breaks</th>
							<th className={TH}>Holiday or day off</th>
							<th className={cn(TH, "text-right")}>Owed</th>
							<th className={cn(TH, "text-right")}>Worked</th>
							<th className={cn(TH, "text-right")}>Adjusted</th>
							<th className={cn(TH, "text-right")}>Balance</th>
						</tr>
						{sheet.brought_forward !== null && (
							<tr className="border-b border-neutral-300">
								<th scope="row" colSpan={8} className={cn(TD, "text-left font-medium")}>
									Balance brought forward
								</th>
								<td className={cn(TD, NUMBER)}>{signedHours(sheet.brought_forward)}</td>
							</tr>
						)}
					</thead>
					<tbody>
						{sheet.days.map((day) => (
							<Row key={day.date} day={day} timezone={sheet.timezone} />
						))}
						<tr className="border-t-2 border-black font-bold">
							<th scope="row" colSpan={5} className={cn(TD, "text-left")}>
								Total
							</th>
							<td className={cn(TD, NUMBER)}>{hoursCell(sheet.expected)}</td>
							<td className={cn(TD, NUMBER)}>{hoursCell(sheet.worked)}</td>
							<td className={cn(TD, NUMBER)}>
								{sheet.adjusted === 0 ? "" : signedHours(sheet.adjusted)}
							</td>
							<td className={cn(TD, NUMBER)}>{signedHours(sheet.carried_forward)}</td>
						</tr>
						{countsHere !== undefined && (
							<tr>
								<th scope="row" colSpan={6} className={cn(TD, "text-left font-medium")}>
									Of these, in this balance
								</th>
								<td className={cn(TD, NUMBER)}>{hoursCell(countsHere)}</td>
								<td colSpan={2} />
							</tr>
						)}
					</tbody>
				</table>
			</Scroller>
			<p className="mt-2 text-neutral-600">
				{sheet.worked_elsewhere > 0 &&
					`${hoursCell(sheet.worked_elsewhere)} of the hours worked were on other projects${sheet.organisation ? ` of ${sheet.organisation}` : ""}. `}
				{countedToo(sheet)}
				Hours in decimals: 7.50 is seven and a half. Times are those of {sheet.timezone}. A day's
				balance is the one at its end.
				{madeWith && ` Made with ${APP_NAME}, ${new URL(HOSTED_WEB).host}.`}
			</p>
			<div className="mt-10 grid grid-cols-2 print:mt-8 gap-10 break-inside-avoid">
				<p className="border-t border-black pt-1">Date and signature, {person}</p>
				<p className="border-t border-black pt-1">Date and signature, employer</p>
			</div>
		</article>
	);
}
