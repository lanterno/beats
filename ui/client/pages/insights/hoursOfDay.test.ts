/** In Zurich, whose clock skips 02:00 on 29 March 2026 and repeats it on 25 October. */
import { afterAll, beforeAll, expect, it } from "vitest";
import { minutesByHour } from "./hoursOfDay";

const zone = process.env.TZ;
beforeAll(() => {
	process.env.TZ = "Europe/Zurich";
});
afterAll(() => {
	if (zone === undefined) delete process.env.TZ;
	else process.env.TZ = zone;
});

/** The hours with anything in them, as [hour, minutes]. */
const worked = (startTime: string, endTime: string) =>
	minutesByHour([{ startTime, endTime }])
		.map((minutes, hour) => [hour, minutes])
		.filter(([, minutes]) => minutes > 0);

it("counts a session in each hour it covers, not in the one it began in", () => {
	expect(worked("2026-12-21T07:30:00Z", "2026-12-21T10:15:00Z")).toEqual([
		[8, 30],
		[9, 60],
		[10, 60],
		[11, 15],
	]);
});

it("goes on past midnight", () => {
	expect(worked("2026-12-21T22:45:00Z", "2026-12-21T23:20:00Z")).toEqual([
		[0, 20],
		[23, 15],
	]);
});

it("leaves the hour the clock skips empty, and gives the repeated one both", () => {
	expect(worked("2026-03-29T00:30:00Z", "2026-03-29T01:30:00Z")).toEqual([
		[1, 30],
		[3, 30],
	]);
	expect(worked("2026-10-25T00:00:00Z", "2026-10-25T02:30:00Z")).toEqual([
		[2, 120],
		[3, 30],
	]);
});
