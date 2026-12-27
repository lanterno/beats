import { expect, it } from "vitest";
import { stopToOffer } from "./stopToOffer";

/** A moment of December 2026, local time. */
const at = (day: number, hour: number, minute = 0) => new Date(2026, 11, day, hour, minute);
const offered = (since: Date | undefined, now: Date) =>
	stopToOffer(since?.toISOString() ?? null, now).getTime();

it("is now for a timer of the same day, and for none", () => {
	expect(offered(at(27, 8), at(27, 17))).toBe(at(27, 17).getTime());
	expect(offered(undefined, at(27, 17))).toBe(at(27, 17).getTime());
});

it("is now for a night shift, up to 12 hours", () => {
	expect(offered(at(26, 21), at(27, 8))).toBe(at(27, 8).getTime());
	expect(offered(at(26, 21), at(27, 9))).toBe(at(27, 9).getTime());
});

it("is the day a timer was left on, at this time of day", () => {
	expect(offered(at(24, 8, 10), at(27, 17, 30))).toBe(at(24, 17, 30).getTime());
});

it("is an hour after a start that is later in the day", () => {
	expect(offered(at(26, 21), at(27, 10))).toBe(at(26, 22).getTime());
	expect(offered(at(26, 21), at(27, 21))).toBe(at(26, 22).getTime());
});
