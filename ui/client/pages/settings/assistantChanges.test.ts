import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { formatTime } from "@/shared/lib";
import { describeChange, describeWhen } from "./assistantChanges";

describe("describeChange", () => {
	it("says something of a change it does not know", () => {
		const change = { action: "note.write", project_id: "a", from_project_id: null };
		expect(describeChange(change, () => "Acme")).toBe("made a change on Acme");
	});
});

describe("describeWhen", () => {
	beforeEach(() => {
		vi.useFakeTimers();
		// Local time: the days are the person's own.
		vi.setSystemTime(new Date(2026, 11, 15, 0, 30));
	});
	afterEach(() => {
		vi.useRealTimers();
	});

	const at = (...when: [number, number, number, number, number]) => new Date(...when).toISOString();

	it.each([
		["today", at(2026, 11, 15, 0, 5)],
		["yesterday", at(2026, 11, 14, 23, 55)],
		["yesterday", at(2026, 11, 14, 0, 0)],
	])("says %s by the local calendar", (day, when) => {
		expect(describeWhen(when)).toBe(`${day} at ${formatTime(when)}`);
	});

	it("dates anything older", () => {
		expect(describeWhen(at(2026, 11, 13, 23, 59))).toMatch(/13.*2026 at /);
	});
});
