import { expect, it } from "vitest";
import type { ApiBeat } from "@/shared/api";
import { hasEnoughForFigures, hasJustBegun } from "./newcomer";

const beat = (start: string, end: string | null) => ({ start, end }) as ApiBeat;

it("waits for finished sessions on three days, not for three sessions", () => {
	const monday = [
		beat("2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z"),
		beat("2026-12-14T11:00:00Z", "2026-12-14T12:00:00Z"),
		beat("2026-12-14T13:00:00Z", "2026-12-14T14:00:00Z"),
	];
	const tuesday = beat("2026-12-15T09:00:00Z", "2026-12-15T10:00:00Z");
	const running = beat("2026-12-16T09:00:00Z", null);
	expect(hasEnoughForFigures([])).toBe(false);
	expect(hasEnoughForFigures([...monday, tuesday, running])).toBe(false);
	expect(
		hasEnoughForFigures([...monday, tuesday, { ...running, end: "2026-12-16T10:00:00Z" }]),
	).toBe(true);
});

it("has just begun from the first finished session, for two weeks", () => {
	const first = beat("2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z");
	const running = beat("2026-12-14T09:00:00Z", null);
	expect(hasJustBegun([running], new Date("2026-12-14T09:30:00Z"))).toBe(false);
	expect(hasJustBegun([first], new Date("2026-12-14T10:00:00Z"))).toBe(true);
	expect(hasJustBegun([first], new Date("2026-12-28T09:00:00Z"))).toBe(false);
});
