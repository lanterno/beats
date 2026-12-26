import { describe, expect, it } from "vitest";
import {
	closes,
	confirm,
	type Day,
	EMPTY,
	type Off,
	owed,
	planned,
	readSheet,
	type Settings,
	type Sheet,
	setDay,
	waiting,
	worked,
} from "./model";
import parity from "./parity.json";

const NINE_TO_FIVE = { start: 540, end: 1020, breaks: [[720, 750]] as [number, number][] };
const SETTINGS: Settings = {
	fullWeek: 40,
	percent: 100,
	canton: "ZH",
	weekdays: [0, 1, 2, 3, 4],
	usual: NINE_TO_FIVE,
	opening: 60,
	from: "2026-12",
};
const sheet = (days: Record<string, Day> = {}, settings = SETTINGS): Sheet => ({
	...EMPTY,
	settings,
	days,
});

it("closes every day of three months where the product does", () => {
	const settings: Settings = {
		...SETTINGS,
		fullWeek: parity.full_week,
		percent: parity.percent,
		canton: parity.canton,
		opening: parity.opening * 60,
		from: parity.from.slice(0, 7),
	};
	const minutes = parity.worked as Record<string, number>;
	const off = parity.off as Record<string, { kind: string; half: boolean }>;
	const days = Object.fromEntries(
		Object.keys(parity.closes).map((date): [string, Day] => {
			const day: Day = {
				times: minutes[date] ? { start: 480, end: 480 + minutes[date], breaks: [] } : null,
			};
			const away = off[date];
			return [date, away ? { ...day, off: away.kind as Off, half: away.half } : day];
		}),
	);
	const mine = ["2026-11", "2026-12", "2027-01"].flatMap((month) =>
		Object.entries(closes(sheet(days, settings), month)),
	);
	expect(mine).toHaveLength(Object.keys(parity.closes).length);
	for (const [date, balance] of mine) {
		expect(balance / 60, date).toBeCloseTo(parity.closes[date as keyof typeof parity.closes], 3);
	}
});

describe("a day", () => {
	it("over midnight counts on, its break too", () => {
		expect(worked({ times: { start: 1320, end: 360, breaks: [[60, 90]] } })).toBe(450);
	});

	it("takes breaks off once, and only inside it", () => {
		const breaks: [number, number][] = [
			[720, 780],
			[750, 790],
			[1200, 1260],
		];
		expect(worked({ times: { start: 540, end: 1020, breaks } })).toBe(410);
	});

	it("keeps to the holidays of its own region, where two share their letters", () => {
		// International Women's Day, a Monday, is a holiday in Berlin and not in Bern.
		const owes = (canton: string, day: string) => owed({ ...SETTINGS, canton }, day);
		expect(owes("DE-BE", "2027-03-08")).toBe(0);
		expect(owes("BE", "2027-03-08")).toBe(480);
	});

	it("is off on Assumption Day in the Bavarian towns that keep it, and nowhere else there", () => {
		// 15 August 2028 is a Tuesday.
		const owes = (canton: string) => owed({ ...SETTINGS, canton }, "2028-08-15");
		expect(owes("DE-BY-C")).toBe(0);
		expect(owes("DE-Augsburg")).toBe(0);
		expect(owes("DE-BY")).toBe(480);
	});

	it("is planned on the usual weekdays, and not on a holiday", () => {
		const fourDays = { ...SETTINGS, weekdays: [0, 1, 2, 3] };
		expect(planned(fourDays, "2026-12-24").times).toEqual(NINE_TO_FIVE);
		expect(planned(fourDays, "2026-12-18").times).toBeNull();
		expect(planned(fourDays, "2026-12-25").times).toBeNull();
	});
});

describe("days nobody has confirmed", () => {
	it("are in no balance", () => {
		expect(closes(sheet(), "2026-12")["2026-12-31"]).toBe(60);
		const one = confirm(sheet(), ["2026-12-01"]);
		expect(closes(one, "2026-12")["2026-12-31"]).toBe(60 + 450 - 480);
	});

	it("wait until today, without weekends and holidays", () => {
		// Friday the 25th is Christmas in Zurich.
		const days = ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"];
		expect(waiting(sheet(), "2026-12-21", "2026-12-27")).toEqual(days);
		expect(waiting(sheet(), "2026-12-21", "2026-12-22")).toEqual(days.slice(0, 2));
	});

	it("confirming a week leaves alone what was said before", () => {
		const sick = setDay(sheet(), "2026-12-22", { times: null, off: "sick" });
		const all = confirm(sick, ["2026-12-21", "2026-12-22"]);
		expect(all.days["2026-12-22"]).toEqual({ times: null, off: "sick" });
	});
});

describe("a backup", () => {
	it("comes back as it was", () => {
		const whole = sheet({
			"2026-12-01": { times: NINE_TO_FIVE },
			"2026-12-02": { times: null, off: "vacation" },
		});
		expect(readSheet(JSON.stringify(whole))).toEqual(whole);
	});

	it("is refused when it is anything else", () => {
		const broken = [
			"",
			"[]",
			'{"version":2,"settings":null,"days":{}}',
			JSON.stringify(sheet({}, { ...SETTINGS, canton: "XX" })),
			JSON.stringify(
				sheet({ "2026-12-01": { times: { start: "8", end: 9, breaks: [] } } as never }),
			),
		];
		expect(broken.map(readSheet)).toEqual(broken.map(() => null));
	});
});
