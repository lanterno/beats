/**
 * The one count of what waits on a decider: the sidebar, the index's cards
 * and the organisation's tabs all read it, and the sidebar is on every page,
 * so what it asks for, and for whom, is as much the point as the number.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AbsenceRequest, Membership, OrgRole } from "../model";
import { useWaitingDecisions } from "./waiting";

const api = vi.hoisted(() => ({
	fetchAbsenceRequests: vi.fn(),
	fetchTimesheets: vi.fn(),
	fetchJoinRequests: vi.fn(),
}));
vi.mock("./organisationApi", async () => ({
	...(await vi.importActual<object>("./organisationApi")),
	...api,
}));

function member(id: string, role: OrgRole, over: Partial<Membership> = {}): Membership {
	return {
		userId: "me",
		role,
		joinedAt: "2026-01-05T09:00:00Z",
		organisation: {
			id,
			name: id,
			weekStart: "monday",
			timezone: "Europe/Berlin",
			createdAt: "2026-01-05T09:00:00Z",
		},
		...over,
	};
}

const dayOff = (date: string): AbsenceRequest => ({
	id: date,
	projectId: "p1",
	userId: "u1",
	date,
	type: "vacation",
	halfDay: false,
	status: "pending",
	requestedAt: "2026-12-01T09:00:00Z",
});

function waitingFor(memberships: Membership[]) {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	const wrapper = ({ children }: { children: ReactNode }) => (
		<QueryClientProvider client={client}>{children}</QueryClientProvider>
	);
	return renderHook(() => useWaitingDecisions(memberships), { wrapper }).result;
}

beforeEach(() => {
	for (const read of Object.values(api)) read.mockReset();
	api.fetchAbsenceRequests.mockResolvedValue([dayOff("2026-12-28"), dayOff("2026-12-29")]);
	api.fetchTimesheets.mockResolvedValue([
		{ status: "submitted" },
		{ status: "approved" },
		{ status: "changes_requested" },
	]);
	api.fetchJoinRequests.mockResolvedValue([{ id: "r1" }]);
});

describe("useWaitingDecisions", () => {
	it("counts a range once and the submitted months, and people asking to join for an admin", async () => {
		const waiting = waitingFor([member("managed", "manager"), member("own", "owner")]);

		await waitFor(() =>
			expect(waiting.current.get("own")).toEqual({ absences: 1, timesheets: 1, joinRequests: 1 }),
		);
		expect(waiting.current.get("managed")).toEqual({ absences: 1, timesheets: 1, joinRequests: 0 });
		// A manager may not read them: asking would be a 403 on every page.
		expect(api.fetchJoinRequests.mock.calls.map(([id]) => id)).toEqual(["own"]);
	});

	it("asks nothing where the caller decides nothing, or where they left", () => {
		const waiting = waitingFor([
			member("work", "member"),
			member("audited", "viewer"),
			member("past", "owner", { leftAt: "2026-09-30T16:00:00Z", leftReason: "left" }),
		]);
		expect(waiting.current.size).toBe(0);
		for (const read of Object.values(api)) expect(read).not.toHaveBeenCalled();
	});

	it("counts nothing for a read that failed, and still counts the others", async () => {
		api.fetchTimesheets.mockRejectedValue(new Error("down"));
		const waiting = waitingFor([member("own", "admin")]);
		await waitFor(() =>
			expect(waiting.current.get("own")).toEqual({ absences: 1, timesheets: 0, joinRequests: 1 }),
		);
	});
});
