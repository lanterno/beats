/**
 * A client's month as a file: the text is the API's figures and nothing
 * else. What can go wrong here is the money's decimal point (per currency),
 * a row that should not be there, a clock read in the wrong zone, and a
 * typed name a spreadsheet would run.
 */
import { describe, expect, it } from "vitest";
import { APP_NAME } from "@/shared/config";
import { clientMonthCsv, clientMonthFilename } from "./clientMonthFile";
import type { BillingEntry, BillingLine, ClientBilling } from "./types";

const HEADER = "kind,client,project,date,through,start,end,hours,rate,amount,currency";
const BYTE_ORDER_MARK = String.fromCharCode(0xfeff);

function line(over: Partial<BillingLine> = {}): BillingLine {
	return {
		projectId: "p1",
		projectName: "Website",
		rateMinor: 8500,
		source: "client",
		first: "2026-10-01",
		last: "2026-10-14",
		hours: 30,
		amountMinor: 255000,
		...over,
	};
}

function entry(over: Partial<BillingEntry> = {}): BillingEntry {
	return {
		beatId: "b1",
		projectId: "p1",
		day: "2026-10-02",
		start: "2026-10-02T07:00:00Z",
		end: "2026-10-02T09:30:00Z",
		hours: 2.5,
		billable: true,
		overridden: false,
		rateMinor: 8500,
		...over,
	};
}

function client(over: Partial<ClientBilling> = {}): ClientBilling {
	return {
		clientId: "c1",
		name: "Studio Kite",
		archived: false,
		currency: "EUR",
		minorUnits: 2,
		running: false,
		billableHours: 30,
		nonBillableHours: 0,
		unpricedHours: 0,
		amountMinor: 255000,
		lines: [line()],
		entries: [],
		...over,
	};
}

const OCTOBER = {
	first: "2026-10-01",
	last: "2026-10-31",
	tz: "Europe/Berlin",
	nameOf: () => "Website",
};

/** The rows after the header, with the mark and the line ends checked on the way. */
function rows(text: string): string[] {
	expect(text.startsWith(`${BYTE_ORDER_MARK}${HEADER}\r\n`)).toBe(true);
	expect(text.endsWith("\r\n")).toBe(true);
	return text.slice(0, -2).split("\r\n").slice(1);
}

describe("clientMonthCsv", () => {
	it("writes the billable entries, then the lines, then the total", () => {
		const billing = client({
			billableHours: 41.5,
			amountMinor: 364250,
			lines: [
				line(),
				line({
					rateMinor: 9500,
					first: "2026-10-15",
					last: "2026-10-31",
					hours: 11.5,
					amountMinor: 109250,
				}),
			],
			entries: [
				entry(),
				// Marked not billable: on the page, in no row of the file.
				entry({ beatId: "b2", day: "2026-10-03", billable: false, rateMinor: undefined }),
				entry({
					beatId: "b3",
					day: "2026-10-15",
					start: "2026-10-15T11:00:00Z",
					end: "2026-10-15T15:15:00Z",
					hours: 4.25,
					rateMinor: 9500,
				}),
			],
		});

		expect(rows(clientMonthCsv(billing, OCTOBER))).toEqual([
			"entry,Studio Kite,Website,2026-10-02,,09:00,11:30,2.50,85.00,,EUR",
			"entry,Studio Kite,Website,2026-10-15,,13:00,17:15,4.25,95.00,,EUR",
			"line,Studio Kite,Website,2026-10-01,2026-10-14,,,30.00,85.00,2550.00,EUR",
			"line,Studio Kite,Website,2026-10-15,2026-10-31,,,11.50,95.00,1092.50,EUR",
			"total,Studio Kite,,2026-10-01,2026-10-31,,,41.50,,3642.50,EUR",
		]);
	});

	it("reads the clock in the zone it is given, on the day the API put the entry", () => {
		// 23:30 on the 2nd in New York, the 3rd in UTC and in most of the world.
		const billing = client({
			entries: [
				entry({ day: "2026-10-02", start: "2026-10-03T03:30:00Z", end: "2026-10-03T05:45:00Z" }),
			],
		});

		const [first] = rows(clientMonthCsv(billing, { ...OCTOBER, tz: "America/New_York" }));
		expect(first).toBe("entry,Studio Kite,Website,2026-10-02,,23:30,01:45,2.50,85.00,,EUR");
	});

	it("puts the decimal point where the currency has it", () => {
		const yen = client({
			currency: "JPY",
			minorUnits: 0,
			amountMinor: 255000,
			lines: [line({ rateMinor: 8500, amountMinor: 255000 })],
		});
		expect(rows(clientMonthCsv(yen, OCTOBER))).toEqual([
			"line,Studio Kite,Website,2026-10-01,2026-10-14,,,30.00,8500,255000,JPY",
			"total,Studio Kite,,2026-10-01,2026-10-31,,,30.00,,255000,JPY",
		]);

		// Three decimals, and an amount under one whole dinar.
		const dinar = client({
			currency: "KWD",
			minorUnits: 3,
			billableHours: 0.02,
			amountMinor: 510,
			lines: [line({ rateMinor: 25500, hours: 0.02, amountMinor: 510 })],
		});
		expect(rows(clientMonthCsv(dinar, OCTOBER))).toEqual([
			"line,Studio Kite,Website,2026-10-01,2026-10-14,,,0.02,25.500,0.510,KWD",
			"total,Studio Kite,,2026-10-01,2026-10-31,,,0.02,,0.510,KWD",
		]);
	});

	it("leaves a rate and an amount blank where there is none", () => {
		const unpriced = line({
			projectId: "p2",
			projectName: "Workshop",
			rateMinor: undefined,
			source: undefined,
			hours: 4,
			amountMinor: undefined,
		});
		const mixed = client({
			billableHours: 34,
			unpricedHours: 4,
			lines: [line(), unpriced],
			entries: [entry({ projectId: "p2", rateMinor: undefined })],
		});
		// The unpriced hours are in the total's hours and not in its amount.
		expect(rows(clientMonthCsv(mixed, { ...OCTOBER, nameOf: () => "Workshop" }))).toEqual([
			"entry,Studio Kite,Workshop,2026-10-02,,09:00,11:30,2.50,,,EUR",
			"line,Studio Kite,Website,2026-10-01,2026-10-14,,,30.00,85.00,2550.00,EUR",
			"line,Studio Kite,Workshop,2026-10-01,2026-10-14,,,4.00,,,EUR",
			"total,Studio Kite,,2026-10-01,2026-10-31,,,34.00,,2550.00,EUR",
		]);

		// With no line priced the total has no amount either, not 0.00.
		const none = client({ billableHours: 4, unpricedHours: 4, amountMinor: 0, lines: [unpriced] });
		expect(rows(clientMonthCsv(none, OCTOBER))).toEqual([
			"line,Studio Kite,Workshop,2026-10-01,2026-10-14,,,4.00,,,EUR",
			"total,Studio Kite,,2026-10-01,2026-10-31,,,4.00,,,EUR",
		]);
	});

	it("keeps a typed name from being run as a formula, and whole", () => {
		const billing = client({
			name: '=HYPERLINK("https://example.com","Kite")',
			lines: [line({ projectName: '-internal, "x"' })],
			entries: [entry()],
		});

		const text = clientMonthCsv(billing, { ...OCTOBER, nameOf: () => "@home" });
		const name = `"'=HYPERLINK(""https://example.com"",""Kite"")"`;
		expect(rows(text)).toEqual([
			`entry,${name},'@home,2026-10-02,,09:00,11:30,2.50,85.00,,EUR`,
			`line,${name},"'-internal, ""x""",2026-10-01,2026-10-14,,,30.00,85.00,2550.00,EUR`,
			`total,${name},,2026-10-01,2026-10-31,,,30.00,,2550.00,EUR`,
		]);
	});
});

describe("clientMonthFilename", () => {
	const name = (first: string, last: string, today: string) =>
		clientMonthFilename("Studio Kite", first, last, today);

	it("names a finished month once, and a running one by where it stops", () => {
		expect(name("2026-10-01", "2026-10-31", "2026-12-29")).toBe(
			`${APP_NAME}-billing-studio-kite-2026-10.csv`,
		);
		expect(name("2026-10-01", "2026-10-15", "2026-10-15")).toBe(
			`${APP_NAME}-billing-studio-kite-2026-10-through-15.csv`,
		);
		// The last day is not over yet: its evening may still add hours.
		expect(name("2026-10-01", "2026-10-31", "2026-10-31")).toBe(
			`${APP_NAME}-billing-studio-kite-2026-10-through-31.csv`,
		);
	});

	it("says where a month stops that was read before it ended and saved after", () => {
		// A page left open over the turn of the month still holds 15 days.
		expect(name("2026-10-01", "2026-10-15", "2026-11-02")).toBe(
			`${APP_NAME}-billing-studio-kite-2026-10-through-15.csv`,
		);
		// February's 28th is its last day, and in a leap year it is not.
		expect(name("2027-02-01", "2027-02-28", "2027-03-02")).toBe(
			`${APP_NAME}-billing-studio-kite-2027-02.csv`,
		);
		expect(name("2028-02-01", "2028-02-28", "2028-03-02")).toBe(
			`${APP_NAME}-billing-studio-kite-2028-02-through-28.csv`,
		);
	});

	it("names a client whose name has nothing to keep", () => {
		expect(clientMonthFilename("***", "2026-10-01", "2026-10-31", "2026-12-29")).toBe(
			`${APP_NAME}-billing-client-2026-10.csv`,
		);
	});
});
