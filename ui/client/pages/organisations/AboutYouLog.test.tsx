/**
 * The audit entries about the member, in "What Acme can see": each line
 * says who did what to their record in words, never an event code or an id,
 * and an empty log says so plainly.
 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { MyAuditEvent } from "@/entities/organisation";
import { APP_NAME } from "@/shared/config";
import { AboutYouLog } from "./AboutYouLog";

const { state } = vi.hoisted(() => ({
	state: {
		pages: [] as unknown[][],
		hasNextPage: false,
		fetchNextPage: (() => undefined) as () => unknown,
	},
}));

vi.mock("@/entities/organisation", async () => {
	const actual =
		await vi.importActual<typeof import("@/entities/organisation")>("@/entities/organisation");
	return {
		...actual,
		useMyAuditLog: () => ({
			data: { pages: state.pages },
			error: null,
			hasNextPage: state.hasNextPage,
			fetchNextPage: state.fetchNextPage,
			isFetchingNextPage: false,
		}),
	};
});

function entry(event: string, fields: Partial<MyAuditEvent> = {}): MyAuditEvent {
	return {
		at: "2026-10-02T09:30:00Z",
		event,
		actorKind: "member",
		byYou: false,
		details: {},
		...fields,
	};
}

afterEach(() => {
	cleanup();
	state.pages = [];
	state.hasNextPage = false;
});

describe("AboutYouLog", () => {
	it("says who did what to the member's record, in words", () => {
		state.pages = [
			[
				entry("timesheet.reopened", {
					actorName: "Ada Lovelace",
					projectName: "Platform",
					details: { month: "2026-09-01", reason: "two days missing" },
				}),
				entry("member.role_changed", {
					actorKind: "operator",
					details: { role: "owner", was: "member" },
				}),
				entry("member.joined", { byYou: true, details: { role: "member" } }),
				// A member whose name is gone reads as the organisation.
				entry("project.assigned", { projectName: "Platform" }),
				entry("contract.holidays", {
					actorName: "Ada Lovelace",
					projectName: "Platform",
					details: { year: 2026, added: 2, renamed: 0, removed: 1, superseded_timesheets: 1 },
				}),
				entry("contract.managed", {
					actorName: "Ada Lovelace",
					projectName: "Platform",
					details: { terms: 1, reach: "2026-10-01", superseded_timesheets: 0 },
				}),
				entry("project.connected", {
					byYou: true,
					details: { name: "Garden", shared_from: "2026-11-14T12:00:00+00:00" },
				}),
			],
		];
		render(<AboutYouLog organisationId="o1" organisationName="Acme" />);

		const items = screen.getAllByRole("listitem").map((li) => li.textContent);
		expect(items[0]).toContain("Ada Lovelace reopened your approved timesheet · Platform");
		expect(items[0]).toContain("September 2026 — “two days missing”");
		expect(items[1]).toContain(`${APP_NAME} changed your role`);
		expect(items[1]).toContain("from Member to Owner");
		expect(items[2]).toContain("You joined");
		expect(items[2]).toContain("as Member");
		expect(items[3]).toContain("Acme put you on a project · Platform");
		expect(items[4]).toContain(
			"Ada Lovelace changed the company holidays on your contract · Platform",
		);
		expect(items[4]).toContain(
			"2 days added, 1 day removed in 2026 · 1 approved month changed by it",
		);
		expect(items[5]).toContain("1 term · counts the hours on all projects from Oct 1, 2026");
		expect(items[6]).toContain("shared from Nov 14, 2026");
		expect(screen.queryByText(/timesheet\.reopened/)).toBeNull();
	});

	it("pages back when there is more", () => {
		const fetchNextPage = vi.fn();
		state.pages = [
			[entry("absence.approved", { actorName: "Ada", details: { date: "2026-10-05" } })],
		];
		state.hasNextPage = true;
		state.fetchNextPage = fetchNextPage;
		render(<AboutYouLog organisationId="o1" organisationName="Acme" />);

		fireEvent.click(screen.getByRole("button", { name: "Show earlier" }));
		expect(fetchNextPage).toHaveBeenCalledOnce();
	});

	it("says so when nothing in the log is about the member", () => {
		state.pages = [[]];
		render(<AboutYouLog organisationId="o1" organisationName="Acme" />);

		expect(screen.getByText("Nothing in Acme's log is about you yet.")).toBeTruthy();
		expect(screen.queryByRole("list")).toBeNull();
	});
});
