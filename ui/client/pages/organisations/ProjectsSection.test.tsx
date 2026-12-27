/**
 * The projects tab's assignment flow: several members on one project show
 * as several chips; the dialog assigns everyone picked in one go; and when
 * there is nobody left to assign, the section says why instead of showing
 * nothing — the gap that used to read as "one user per project".
 */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { toast } from "sonner";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Assignment, Member, OrgProject } from "@/entities/organisation";
import { ApiError } from "@/shared/api";
import { ProjectsSection } from "./ProjectsSection";

vi.mock("./ManagedContractDialog", () => ({
	AROUND_THE_TERMS: "Region and end",
	ManagedContractDialog: ({ memberName }: { memberName: string }) => (
		<div role="dialog" aria-label={`${memberName}'s contract`} />
	),
}));

const { state, assignMembers, unassign } = vi.hoisted(() => ({
	state: {
		projects: [] as unknown[],
		members: [] as unknown[],
	},
	assignMembers: vi.fn().mockResolvedValue([]),
	unassign: vi.fn(),
}));

vi.mock("@/entities/organisation", async () => {
	const actual =
		await vi.importActual<typeof import("@/entities/organisation")>("@/entities/organisation");
	return {
		...actual,
		useOrgProjects: () => ({ data: state.projects, error: null }),
		useMembers: () => ({ data: state.members, error: null }),
		useAssignMembers: () => ({ isPending: false, mutateAsync: assignMembers }),
		useUnassignMember: () => ({ isPending: false, mutate: unassign }),
	};
});

function member(userId: string, name: string): Member {
	return {
		userId,
		name,
		email: `${name.toLowerCase()}@acme.test`,
		role: "member",
		joinedAt: "2026-01-05T09:00:00Z",
	};
}

function assignment(userId: string, name: string): Assignment {
	return {
		userId,
		name,
		sharedFrom: "2026-02-01T09:00:00Z",
		assignedAt: "2026-02-01T09:00:00Z",
		hasContract: false,
	};
}

function project(members: Assignment[]): OrgProject {
	return { id: "p1", name: "Platform", archived: false, kind: "day_job", members };
}

function renderSection() {
	render(
		<MemoryRouter>
			<ProjectsSection organisationId="o1" />
		</MemoryRouter>,
	);
}

afterEach(() => {
	cleanup();
	assignMembers.mockClear();
});

describe("ProjectsSection", () => {
	it("shows a chip per member on the project", () => {
		state.members = [member("u1", "Nour"), member("u2", "Omar"), member("u3", "Lina")];
		state.projects = [project([assignment("u1", "Nour"), assignment("u2", "Omar")])];
		renderSection();

		expect(screen.getByText("Nour")).toBeInTheDocument();
		expect(screen.getByText("Omar")).toBeInTheDocument();
		expect(screen.getByRole("button", { name: "Assign members to Platform" })).toBeInTheDocument();
	});

	it("assigns everyone picked in the dialog in one go", async () => {
		state.members = [member("u1", "Nour"), member("u2", "Omar"), member("u3", "Lina")];
		state.projects = [project([assignment("u1", "Nour")])];
		renderSection();

		fireEvent.click(screen.getByRole("button", { name: "Assign members to Platform" }));
		// Only the members not yet on it are offered.
		expect(screen.queryByRole("checkbox", { name: /Nour/ })).not.toBeInTheDocument();
		fireEvent.click(screen.getByRole("checkbox", { name: /Omar/ }));
		fireEvent.click(screen.getByRole("checkbox", { name: /Lina/ }));
		fireEvent.click(screen.getByRole("button", { name: "Assign 2 members" }));

		expect(assignMembers).toHaveBeenCalledWith({ projectId: "p1", userIds: ["u2", "u3"] });
		// The dialog closes once the assignments have landed.
		await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
	});

	it("says whose contract from before came back with the assignment", async () => {
		state.members = [member("u1", "Nour"), member("u2", "Omar")];
		state.projects = [project([])];
		const back = { ...assignment("u2", "Omar"), hasContract: true };
		assignMembers.mockResolvedValueOnce([assignment("u1", "Nour"), back]);
		const said = vi.spyOn(toast, "success");
		renderSection();
		fireEvent.click(screen.getByRole("button", { name: "Assign members to Platform" }));
		for (const box of screen.getAllByRole("checkbox")) fireEvent.click(box);
		fireEvent.click(screen.getByRole("button", { name: "Assign 2 members" }));
		await waitFor(() =>
			expect(said).toHaveBeenCalledWith(
				"2 members are on Platform",
				expect.objectContaining({
					description: expect.stringContaining("With the contract from before: Omar."),
				}),
			),
		);
	});

	it("says every member is on the project instead of hiding the control", () => {
		state.members = [member("u1", "Nour"), member("u2", "Omar")];
		state.projects = [project([assignment("u1", "Nour"), assignment("u2", "Omar")])];
		renderSection();

		expect(screen.queryByRole("button", { name: /Assign members/ })).not.toBeInTheDocument();
		expect(screen.getByText("Every member is on this project.")).toBeInTheDocument();
	});

	it("offers company holidays on a day job somebody is on, and nowhere else", () => {
		state.members = [member("u1", "Nour")];
		const left = { ...assignment("u1", "Nour"), endedAt: "2026-03-01T09:00:00Z" };
		state.projects = [
			project([assignment("u1", "Nour")]),
			{ ...project([assignment("u1", "Nour")]), id: "p2", name: "Gig", kind: "freelance" },
			{ ...project([left]), id: "p3", name: "Empty" },
		];
		renderSection();

		const offered = screen.getAllByRole("button", { name: /^Company holidays on/ });
		expect(offered.map((b) => b.getAttribute("aria-label"))).toEqual([
			"Company holidays on Platform",
		]);
	});

	it("leads to the contract that has to end before somebody is taken off", async () => {
		state.members = [member("u1", "Nour"), member("u2", "Omar")];
		state.projects = [project([assignment("u2", "Omar")])];
		unassign.mockImplementation((_which, { onError }) =>
			onError(new ApiError(409, "End it first.", "CONTRACT_COUNTS_OTHERS")),
		);
		renderSection();

		fireEvent.click(screen.getByRole("button", { name: "Take Omar off Platform" }));
		fireEvent.click(await screen.findByRole("button", { name: "Take off" }));
		fireEvent.click(await screen.findByRole("button", { name: "Open the contract" }));
		expect(await screen.findByRole("dialog", { name: "Omar's contract" })).toBeInTheDocument();
	});

	it("points the only member at inviting people", () => {
		state.members = [member("u1", "Nour")];
		state.projects = [project([assignment("u1", "Nour")])];
		renderSection();

		expect(screen.queryByRole("button", { name: /Assign members/ })).not.toBeInTheDocument();
		expect(screen.getByRole("link", { name: "invite people" })).toHaveAttribute(
			"href",
			"/?tab=people",
		);
	});
});
