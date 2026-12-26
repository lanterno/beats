import assert from "node:assert/strict";
import { test } from "node:test";
import { holidayOn } from "../src/calendar.ts";
import {
	closes,
	type Contract,
	type Day,
	elapsed,
	empty,
	type Off,
	readContract,
	isForgotten,
	stopped,
	unended,
	vacationIn,
	worked,
} from "../src/model.ts";
import parity from "./parity.json" with { type: "json" };

const CONTRACT: Contract = {
	terms: [{ from: "2026-12-01", hours: 40, percent: 100 }],
	opening: 60,
	country: "CH",
	region: "ZH",
	weekdays: [0, 1, 2, 3],
	vacation: 25,
};
const spans = (...all: [number, number | null][]): Day => ({
	spans: all.map(([from, to]) => ({ from, to })),
});

test("every day of three months closes where LifePete closes it", () => {
	const minutes = parity.worked as Record<string, number>;
	const off = parity.off as Record<string, { kind: string; half: boolean }>;
	const days = new Map(
		Object.keys(parity.closes).flatMap((date): [string, Day][] => {
			const day = minutes[date] ? spans([480, 480 + minutes[date]]) : { spans: [] };
			const away = off[date];
			if (away) return [[date, { ...day, off: away.kind as Off, half: away.half }]];
			return minutes[date] ? [[date, day]] : [];
		}),
	);
	const { terms, country, region, opening } = parity;
	const mine = closes(
		{ ...CONTRACT, terms, country, region, opening: opening * 60 },
		days,
		"2027-01-31",
	);
	assert.equal(mine.size, Object.keys(parity.closes).length);
	for (const [date, hours] of Object.entries(parity.closes)) {
		assert.ok(Math.abs(mine.get(date)! / 60 - hours) < 0.001, date);
	}
});

test("hours over midnight count on, and two that overlap count once", () => {
	assert.equal(worked(spans([1320, 360])), 480);
	assert.equal(worked(spans([540, 720], [600, 780])), 240);
	assert.equal(worked(spans([1320, 60], [1380, 120])), 240);
	assert.equal(worked(spans([540, null])), 0);
});

test("a region adds to its country's holidays, and may take one away", () => {
	assert.equal(holidayOn("DE", "", "2026-01-06"), null);
	assert.equal(holidayOn("DE", "BY", "2026-01-06", "de"), "Heilige Drei Könige");
	assert.equal(holidayOn("DE", "BY", "2026-12-25"), "Christmas Day");
	// Columbus Day is none in Hawaii.
	assert.equal(holidayOn("US", "", "2026-10-12"), "Columbus Day");
	assert.equal(holidayOn("US", "HI", "2026-10-12"), null);
	assert.equal(holidayOn("", "", "2026-12-25"), null);
});

test("an empty day is asked about on the days usually worked, once it is over", () => {
	const week = ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"];
	const days = new Map([["2026-12-22", spans([540, 1020])]]);
	assert.deepEqual(empty(CONTRACT, days, week, "2026-12-24"), ["2026-12-21", "2026-12-23"]);
});

test("vacation costs nothing on a holiday, half on half a day, and counts from January", () => {
	const off = (half = false): Day => ({ spans: [], off: "vacation", half });
	const days = new Map([
		["2026-11-02", off()],
		["2026-12-23", off()],
		["2026-12-24", off(true)],
		["2026-12-25", off()],
		["2027-01-04", off()],
	]);
	assert.deepEqual(vacationIn(CONTRACT, days, "2026", "2026-12-23"), { taken: 2.5, ahead: 0.5 });
});

test("the clock goes on over midnight and stops on the day it started", () => {
	const night = spans([540, 600], [1320, null]);
	const running = unended(new Map([["2026-12-21", night]]))[0]!;
	assert.deepEqual(running, { date: "2026-12-21", from: 1320 });
	assert.equal(elapsed(running, { today: "2026-12-22", minute: 60 }), 180);
	assert.deepEqual(stopped(night, 1320, 60), spans([540, 600], [1320, 60]));
	assert.deepEqual(stopped(night, 1320, 1320), spans([540, 600]));
});

test("of two clocks the later one runs, and one left on overnight was forgotten", () => {
	const days = new Map([
		["2026-12-22", spans([540, null])],
		["2026-12-21", spans([480, 600], [1320, null])],
	]);
	const [running, old] = unended(days);
	assert.deepEqual([running!.date, old!.date], ["2026-12-22", "2026-12-21"]);
	const from = { date: "2026-12-21", from: 510 };
	assert.equal(isForgotten(from, { today: "2026-12-21", minute: 1439 }), false);
	assert.equal(isForgotten({ ...from, from: 1320 }, { today: "2026-12-22", minute: 360 }), false);
	assert.equal(isForgotten(from, { today: "2026-12-22", minute: 495 }), true);
});

test("a contract out of the settings file is whole or none", () => {
	assert.deepEqual(readContract(JSON.parse(JSON.stringify(CONTRACT))), CONTRACT);
	assert.equal(readContract({ ...CONTRACT, terms: [] }), null);
	assert.equal(readContract({ ...CONTRACT, terms: [{ from: "2026-02-30", hours: 40 }] }), null);
	// The year 2, on the way to 2026.
	const early = { from: "0002-01-01", hours: 40, percent: 100 };
	assert.equal(readContract({ ...CONTRACT, terms: [early] }), null);
	const odd = readContract({ ...CONTRACT, country: "XX", opening: "9", vacation: -1 })!;
	assert.deepEqual([odd.country, odd.region, odd.opening, odd.vacation], ["", "", 0, null]);
});
