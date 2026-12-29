/**
 * One client's month as a file (docs/billing.md, "The month as a file"):
 * a CSV written in the browser from the `ClientBilling` the Clients page
 * already holds, so the file is what the page shows and no request is made
 * for it. Nothing is priced, summed or rounded here: hours are the API's
 * hundredths, written with two decimals as the panel's table writes a
 * line's, and money is the API's integer minor units with the decimal point
 * put in (`minorToInput`), never through a float.
 *
 * The house format of the timesheet's file: RFC 4180, a comma between
 * cells, a dot for decimals, CRLF line ends, one header row. Unlike that
 * one it starts with a byte order mark, because it carries typed names and
 * a spreadsheet opened by a double click reads a file without one in the
 * machine's old code page.
 *
 * One header, three kinds of row told apart by the first cell:
 * `entry`, each billable entry, oldest first, with its day, clock, hours
 * and rate and no amount (an amount is rounded once per line, so an entry
 * has none); `line`, each of the month's lines as the panel's table lists
 * them; `total`, one row, last. A sum over a column filters on `kind`.
 * A new column goes last.
 */

import { APP_NAME } from "@/shared/config";
import { addIsoDays, fileSlug, minorToInput, parseUtcIso, typedCsvCell } from "@/shared/lib";
import { monthOf } from "./billingMonth";
import type { ClientBilling } from "./types";

const COLUMNS = [
	"kind",
	"client",
	"project",
	"date",
	"through",
	"start",
	"end",
	"hours",
	"rate",
	"amount",
	"currency",
];

/** Written as the escape: the character itself shows in no editor. */
const BYTE_ORDER_MARK = "\uFEFF";

interface ClientMonthFile {
	/** The month's first day and the last one read, today while it runs: 'YYYY-MM-DD'. */
	first: string;
	last: string;
	/** The zone the page read the month in, which the clock times are written in. */
	tz: string;
	/** An entry's project by name, as the panel's entries name it. */
	nameOf: (projectId: string) => string;
}

/** The text of the file. */
export function clientMonthCsv(
	billing: ClientBilling,
	{ first, last, tz, nameOf }: ClientMonthFile,
): string {
	const { currency, minorUnits } = billing;
	const client = typedCsvCell(billing.name);
	const money = (minor: number | undefined) =>
		minor === undefined ? "" : minorToInput(minor, minorUnits);
	// "09:00" in `tz`, on a clock that never reads 24.
	const clock = new Intl.DateTimeFormat("en-GB", {
		timeZone: tz,
		hour: "2-digit",
		minute: "2-digit",
		hourCycle: "h23",
	});

	const rows: string[][] = [COLUMNS];
	for (const entry of billing.entries) {
		if (!entry.billable) continue;
		rows.push([
			"entry",
			client,
			typedCsvCell(nameOf(entry.projectId)),
			entry.day,
			"",
			clock.format(parseUtcIso(entry.start)),
			clock.format(parseUtcIso(entry.end)),
			entry.hours.toFixed(2),
			money(entry.rateMinor),
			"",
			currency,
		]);
	}
	for (const line of billing.lines) {
		rows.push([
			"line",
			client,
			typedCsvCell(line.projectName),
			line.first,
			line.last,
			"",
			"",
			line.hours.toFixed(2),
			money(line.rateMinor),
			money(line.amountMinor),
			currency,
		]);
	}
	// The panel's condition for showing the month's amount: one line has one.
	const priced = billing.lines.some((line) => line.amountMinor !== undefined);
	rows.push([
		"total",
		client,
		"",
		first,
		last,
		"",
		"",
		billing.billableHours.toFixed(2),
		"",
		priced ? money(billing.amountMinor) : "",
		currency,
	]);
	return `${BYTE_ORDER_MARK}${rows.map((row) => `${row.join(",")}\r\n`).join("")}`;
}

/**
 * "LifePete-billing-studio-kite-2026-10.csv" for the days `first` through
 * `last`, and "…-2026-10-through-15.csv" for a month that may still grow:
 * the one `todayIso` is in, its last day too, and one that was read before
 * it ended, whenever it is saved. So a finished month keeps one name, and
 * any other says where the file stops. A name with nothing to keep reads
 * "client".
 */
export function clientMonthFilename(
	clientName: string,
	first: string,
	last: string,
	todayIso: string,
): string {
	const month = monthOf(first);
	// The day after `last` is in the month too: it was read before it ended.
	const cutShort = monthOf(addIsoDays(last, 1)) === month;
	const stopped = cutShort || month === monthOf(todayIso) ? `-through-${last.slice(8, 10)}` : "";
	return `${APP_NAME}-billing-${fileSlug(clientName, "client")}-${month}${stopped}.csv`;
}
