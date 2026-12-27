import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { ProjectWithDuration } from "@/entities/project";

const api = vi.hoisted(() => ({
	memberships: [] as unknown[],
	invitations: [] as unknown[],
	create: vi.fn(),
	zone: "Europe/Zurich",
}));
vi.mock("@/entities/organisation", async (actual) => ({
	...(await actual<typeof import("@/entities/organisation")>()),
	useMemberships: () => ({ data: api.memberships, isFetched: true }),
	useInvitations: () => ({ data: api.invitations, isFetched: true }),
}));
vi.mock("@/entities/project", async (actual) => ({
	...(await actual<typeof import("@/entities/project")>()),
	useCreateProject: () => ({ mutateAsync: api.create, error: null }),
	useHolidayRegions: () => ({
		data: [
			{ code: "CH", name: "Switzerland", subdivisions: [{ code: "ZH", name: "Zürich" }] },
			{ code: "NL", name: "Netherlands", subdivisions: [] },
		],
	}),
}));
vi.mock("@/shared/lib", async (actual) => ({
	...(await actual<typeof import("@/shared/lib")>()),
	browserTimeZone: () => api.zone,
}));

import { FirstRun } from "./FirstRun";

const play = vi.fn();

function open(projects: ProjectWithDuration[] = []) {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<MemoryRouter>
				<FirstRun projects={projects} timer={{ runningProjectId: null, play, stop: vi.fn() }} />
			</MemoryRouter>
		</QueryClientProvider>,
	);
	return userEvent.setup();
}

const start = () => screen.getByRole("button", { name: "Start the clock" });

beforeEach(() => {
	Object.assign(api, { memberships: [], invitations: [], zone: "Europe/Zurich" });
	api.create.mockReset().mockResolvedValue({ id: "new" });
	play.mockReset().mockResolvedValue(true);
});
afterEach(cleanup);

it("starts the clock with one name and one press", async () => {
	const user = open();
	await user.click(start());
	expect(api.create).not.toHaveBeenCalled();
	expect(screen.getByRole("textbox")).toHaveAccessibleDescription("Give it a name.");

	await user.type(screen.getByRole("textbox", { name: "What are you working on?" }), " Garden ");
	await user.click(start());
	expect(api.create).toHaveBeenCalledWith({ name: "Garden", kind: "side_project" });
	expect(play).toHaveBeenCalledWith("new");
});

it("asks a day job for the canton, which no time zone tells", async () => {
	const user = open();
	await user.type(screen.getByRole("textbox"), "Acme");
	await user.click(screen.getByRole("radio", { name: /Day job/ }));
	expect(screen.getByLabelText("Public holidays of")).toHaveValue("CH");
	await user.click(start());
	expect(api.create).not.toHaveBeenCalled();

	const region = screen.getByLabelText("Canton, state or region");
	expect(region).toHaveFocus();
	await user.selectOptions(region, "ZH");
	await user.click(start());
	expect(api.create.mock.calls[0][0]).toMatchObject({
		name: "Acme",
		kind: "day_job",
		contract: {
			terms: [{ schedule_type: "custom", weekly_hours: 40 }],
			holiday_country: "CH",
			holiday_subdivision: "ZH",
		},
	});
});

it("leads somebody here for a team to make an organisation", () => {
	open();
	expect(screen.getByRole("link", { name: "Make an organisation" })).toHaveAttribute(
		"href",
		"/organisations",
	);
});

it("tells an organisation's new member where their projects come from, before asking", () => {
	api.memberships = [{ organisation: { id: "o", name: "Acme" }, role: "member" }];
	open();
	expect(screen.getByText(/An admin at Acme gives you its projects/)).toBeInTheDocument();
	expect(screen.getByText(/No organisation sees it/)).toBeInTheDocument();
	expect(screen.queryByText("What are you working on?")).not.toBeInTheDocument();
	expect(screen.queryByText(/Here for a team/)).not.toBeInTheDocument();
});

it("offers the projects there are instead of asking for one", async () => {
	const user = open([{ id: "p", name: "Platform", color: "#fff" } as ProjectWithDuration]);
	expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
	await user.click(screen.getByRole("button", { name: "Start the timer on Platform" }));
	expect(play).toHaveBeenCalledWith("p");
});
