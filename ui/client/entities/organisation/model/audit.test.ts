import { describe, expect, it } from "vitest";
import { auditDetail } from "./audit";

const detail = (event: string, details: Record<string, unknown>) => auditDetail({ event, details });

describe("auditDetail", () => {
	it("says since when a contract counts, that its end was set, and which months it moved", () => {
		expect(
			detail("contract.managed", {
				terms: 1,
				reach: "2026-11-16",
				ended_on: "2026-12-20",
				superseded_timesheets: 1,
			}),
		).toBe(
			"1 term · counts the hours on all projects from Nov 16, 2026 · ends on Dec 20, 2026 · 1 approved month changed by it",
		);
		expect(detail("contract.managed", { terms: 1, ended_on: "none" })).toBe(
			"1 term · no end date any more",
		);
	});

	it("names the day a project was shared from as it was chosen, wherever it is read", () => {
		expect(detail("project.connected", { shared_from: "2026-11-01" })).toBe(
			"shared from Nov 1, 2026",
		);
	});

	it("says what a merge deleted, which stands nowhere else", () => {
		const merged = { source: "Quay", target: "Dock", moved: { beats: 40 } };
		expect(
			detail("project.merged", {
				...merged,
				dropped_days: { absences: 2, adjustments: 1 },
				dropped_timesheets: 1,
			}),
		).toBe(
			"Quay into Dock · 3 days off or adjustments on both deleted · 1 timesheet not yet approved deleted",
		);
		expect(
			detail("project.merged", { ...merged, dropped_days: { absences: 0 }, dropped_timesheets: 0 }),
		).toBe("Quay into Dock");
	});

	it("shows an event it has no words for as it came, but no id and no nested form", () => {
		expect(detail("badge.given", { badge_id: "b1", colour: "red", fields: { a: 1 } })).toBe(
			"colour: red",
		);
		expect(detail("invite.revoked", { invite_id: "i1" })).toBeUndefined();
	});
});
