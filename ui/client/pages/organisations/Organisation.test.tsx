/**
 * What the organisation page shows for which role, tab by tab: every member
 * gets the plain account of what the organisation can see and the way out;
 * the members, invites and projects are an admin's. And when the API answers
 * 404 — the membership ended, or never was — the page points at the
 * archive rather than at nothing.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Membership, OrgRole } from "@/entities/organisation";
import { ApiError } from "@/shared/api";
import { config } from "@/shared/config";
import Organisation from "./Organisation";

const { state, idle, list } = vi.hoisted(() => ({
	state: {
		membership: { data: undefined, error: null, refetch: () => {}, isFetching: false } as {
			data?: unknown;
			error: unknown;
			refetch: () => void;
			isFetching: boolean;
		},
		members: [] as unknown[],
		waiting: new Map<string, unknown>(),
	},
	idle: () => ({ isPending: false, mutate: vi.fn(), mutateAsync: vi.fn() }),
	list: () => ({ data: [], error: null }),
}));

vi.mock("@/entities/organisation", async () => {
	const actual =
		await vi.importActual<typeof import("@/entities/organisation")>("@/entities/organisation");
	return {
		...actual,
		useMembership: () => state.membership,
		useMembers: () => ({ data: state.members, error: null }),
		useInvites: list,
		useJoinRequests: list,
		useOrgProjects: list,
		useLeaveOrganisation: idle,
		useUpdateOrganisation: idle,
		useSetMemberRole: idle,
		useRemoveMember: idle,
		useCreateInvite: idle,
		useRevokeInvite: idle,
		useDecideJoinRequest: idle,
		useAssignMembers: idle,
		useUnassignMember: idle,
		useCreateOrgProject: idle,
		useUpdateOrgProject: idle,
		useTeams: list,
		useAbsenceRequests: list,
		useTimesheets: list,
		useWaitingDecisions: () => state.waiting,
		useAuditLog: () => ({ data: { pages: [[]] }, error: null }),
		useMyAuditLog: () => ({ data: { pages: [[]] }, error: null }),
		useManagedContract: list,
		useSaveTeam: idle,
		useDeleteTeam: idle,
		useDecideAbsenceRequest: idle,
		useDecideTimesheet: idle,
		useReopenTimesheet: idle,
		useSubmitTimesheet: idle,
		useSetManagedContract: idle,
		useEnterTime: idle,
	};
});
vi.mock("@/entities/project", async () => {
	const actual = await vi.importActual<typeof import("@/entities/project")>("@/entities/project");
	return { ...actual, useProjects: list };
});
vi.mock("@/features/auth", () => ({
	useAuth: () => ({
		isAuthenticated: true,
		isLoading: false,
		token: "t",
		user: { email: "me@example.com", displayName: "Me" },
	}),
}));

function membership(role: OrgRole): Membership {
	return {
		userId: "u-me",
		organisation: {
			id: "o1",
			name: "Acme",
			weekStart: "monday",
			timezone: "Europe/Berlin",
			createdAt: "2026-01-05T09:00:00Z",
		},
		role,
		joinedAt: "2026-01-05T09:00:00Z",
	};
}

/** What `useMembership` answers; the page reads `refetch` on a failure. */
function setMembership(data: Membership | undefined, error: unknown = null) {
	state.membership = { data, error, refetch: () => {}, isFetching: false };
}

function renderPage() {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<MemoryRouter initialEntries={["/organisations/o1"]}>
				<Routes>
					<Route path="/organisations/:id" element={<Organisation />} />
				</Routes>
			</MemoryRouter>
		</QueryClientProvider>,
	);
}

afterEach(() => {
	cleanup();
	state.waiting = new Map();
});

/** Switch to the tab named `name` in the organisation tablist. */
function openTab(name: string) {
	fireEvent.click(screen.getByRole("tab", { name }));
}

describe("Organisation", () => {
	it("as a member, has one tab: what Acme can see, your timesheets, and the way out", () => {
		setMembership(membership("member"));
		renderPage();

		expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Timesheets"]);
		expect(screen.getByRole("heading", { name: "What Acme can see" })).toBeInTheDocument();
		expect(screen.getByRole("link", { name: "See the actual data" })).toHaveAttribute(
			"href",
			"/organisations/o1/visible",
		);
		expect(screen.getByRole("button", { name: "Leave Acme" })).toBeInTheDocument();
		expect(screen.queryByRole("heading", { name: "Members" })).not.toBeInTheDocument();
		expect(screen.queryByRole("heading", { name: "Absence requests" })).not.toBeInTheDocument();
		expect(screen.queryByRole("heading", { name: "Timesheets" })).not.toBeInTheDocument();
		expect(screen.queryByRole("heading", { name: "Audit log" })).not.toBeInTheDocument();
		expect(screen.getByRole("heading", { name: "Your timesheets" })).toBeInTheDocument();
		expect(screen.queryByRole("link", { name: "This month's record" })).not.toBeInTheDocument();
		// The archive used to be reachable only from the index, or from the
		// 404; it is a control in the page bar now.
		expect(screen.getByRole("link", { name: "Your hours in this organisation" })).toHaveAttribute(
			"href",
			"/organisations/o1/archive",
		);
	});

	it("as a manager, lands on the approvals but has no admin tabs", () => {
		setMembership(membership("manager"));
		renderPage();

		expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
			"Approvals",
			"Timesheets",
		]);
		expect(screen.getByRole("heading", { name: "Absence requests" })).toBeInTheDocument();
		expect(screen.getByRole("heading", { name: "Timesheets" })).toBeInTheDocument();
		expect(screen.queryByRole("heading", { name: "Members" })).not.toBeInTheDocument();
		// A manager reads the teams — their scope — but cannot edit them.
		expect(screen.getByRole("heading", { name: /Teams/ })).toBeInTheDocument();
		expect(screen.queryByRole("button", { name: /New team/ })).not.toBeInTheDocument();
		expect(screen.queryByRole("heading", { name: "Audit log" })).not.toBeInTheDocument();
	});

	it("as an owner, has every tab, each with its sections", () => {
		setMembership(membership("owner"));
		renderPage();

		expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
			"People",
			"Projects",
			"Approvals",
			"Timesheets",
			"Audit",
			"Settings",
		]);

		expect(screen.getByRole("heading", { name: "Members" })).toBeInTheDocument();
		expect(screen.getByRole("heading", { name: /Teams/ })).toBeInTheDocument();
		expect(screen.getByRole("heading", { name: /Invites/ })).toBeInTheDocument();

		openTab("Projects");
		expect(screen.getByRole("heading", { name: /Projects/ })).toBeInTheDocument();

		openTab("Approvals");
		expect(screen.getByRole("heading", { name: "Absence requests" })).toBeInTheDocument();
		expect(screen.getByRole("heading", { name: "Timesheets" })).toBeInTheDocument();

		openTab("Timesheets");
		expect(screen.getByRole("heading", { name: "Your timesheets" })).toBeInTheDocument();
		expect(screen.getByRole("heading", { name: "What Acme can see" })).toBeInTheDocument();
		// An admin leaves from Settings, not here.
		expect(screen.queryByRole("button", { name: "Leave Acme" })).not.toBeInTheDocument();

		openTab("Audit");
		expect(screen.getByRole("heading", { name: "Audit log" })).toBeInTheDocument();

		openTab("Settings");
		expect(screen.getByRole("heading", { name: "Settings" })).toBeInTheDocument();
		expect(screen.getByRole("button", { name: "Leave Acme" })).toBeInTheDocument();

		expect(screen.getByRole("link", { name: "This month's record" })).toHaveAttribute(
			"href",
			"/organisations/o1/record",
		);
	});

	it("says that an unpaid organisation is read-only, and to an admin what is left to do", () => {
		const unpaid = (role: OrgRole) => {
			const mine = membership(role);
			return { ...mine, organisation: { ...mine.organisation, readOnly: true } };
		};
		setMembership(unpaid("member"));
		renderPage();
		expect(screen.getByRole("status")).toHaveTextContent(/your own hours go on as before\.$/);
		cleanup();
		setMembership(unpaid("admin"));
		renderPage();
		expect(screen.getByRole("status")).toHaveTextContent(/You can still remove members/);
	});

	it("tells an owner alone what the seats will cost, and on lifepete.com alone", () => {
		const { docsUrl } = config;
		const seats = () => screen.queryByRole("region", { name: "Seats" });
		state.members = Array.from({ length: 6 }, (_, n) => ({
			userId: `u-${n}`,
			name: `Member ${n}`,
			email: `m${n}@example.com`,
			role: "member",
			joinedAt: "2026-01-05T09:00:00Z",
		}));
		try {
			for (const [role, docs] of [
				["owner", ""],
				["admin", "/docs"],
			] as const) {
				config.docsUrl = docs;
				setMembership(membership(role));
				renderPage();
				expect(seats()).not.toBeInTheDocument();
				cleanup();
			}
			setMembership(membership("owner"));
			renderPage();
			expect(seats()).toHaveTextContent(/6 seats.*€48 a month.*Free during the beta/);
		} finally {
			config.docsUrl = docsUrl;
			state.members = [];
		}
	});

	it("wears what waits on the tab it is decided on", () => {
		setMembership(membership("owner"));
		state.waiting = new Map([["o1", { joinRequests: 1, absences: 2, timesheets: 3 }]]);
		renderPage();

		expect(screen.getByRole("tab", { name: /^People ?1 ?waiting$/ })).toBeInTheDocument();
		expect(screen.getByRole("tab", { name: /^Approvals ?5 ?waiting$/ })).toBeInTheDocument();
	});

	it("an unknown ?tab= falls back to the first tab the role can see", () => {
		setMembership(membership("owner"));
		render(
			<QueryClientProvider client={new QueryClient()}>
				<MemoryRouter initialEntries={["/organisations/o1?tab=nonsense"]}>
					<Routes>
						<Route path="/organisations/:id" element={<Organisation />} />
					</Routes>
				</MemoryRouter>
			</QueryClientProvider>,
		);

		expect(screen.getByRole("tab", { name: "People" })).toHaveAttribute("aria-selected", "true");
		expect(screen.getByRole("heading", { name: "Members" })).toBeInTheDocument();
	});

	it("tells the sole owner to hand the role on before leaving", () => {
		setMembership(membership("owner"));
		state.members = [
			{ userId: "u-me", name: "Me", email: "me@example.com", role: "owner", joinedAt: "x" },
			{ userId: "u2", name: "Ada", email: "a@example.com", role: "admin", joinedAt: "x" },
		];
		renderPage();
		openTab("Settings");

		expect(screen.getByRole("button", { name: /Leave Acme/ })).toBeDisabled();
		expect(screen.getByText(/only owner/)).toBeInTheDocument();
	});

	it("lets an owner leave once there is a second one", () => {
		setMembership(membership("owner"));
		state.members = [
			{ userId: "u-me", name: "Me", email: "me@example.com", role: "owner", joinedAt: "x" },
			{ userId: "u2", name: "Ada", email: "a@example.com", role: "owner", joinedAt: "x" },
		];
		renderPage();
		openTab("Settings");

		expect(screen.getByRole("button", { name: /Leave Acme/ })).toBeEnabled();
	});

	it("when not a member, says so and points at the archive", () => {
		setMembership(undefined, new ApiError(404, "Not a member"));
		renderPage();

		expect(screen.getByRole("alert")).toHaveTextContent(
			"You're not a member of this organisation.",
		);
		expect(screen.getByRole("link", { name: "Your hours" })).toHaveAttribute(
			"href",
			"/organisations/o1/archive",
		);
	});

	it("a read that failed for any other reason is not 'not a member'", () => {
		setMembership(undefined, new ApiError(500, "Upstream exploded"));
		renderPage();

		expect(screen.getByRole("alert")).toHaveTextContent("This organisation couldn't be loaded.");
		expect(screen.queryByText(/not a member/)).not.toBeInTheDocument();
		// The way on is the read again, not someone else's archive.
		expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
		expect(screen.queryByRole("link", { name: "Your hours" })).not.toBeInTheDocument();
	});
});
