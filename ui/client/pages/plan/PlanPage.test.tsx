import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const { save, projects } = vi.hoisted(() => ({
	save: vi.fn(),
	projects: { data: undefined as object[] | undefined },
}));
vi.mock("@/entities/planning", () => ({
	useUpsertWeeklyPlan: () => ({ mutate: save }),
	useWeeklyPlan: () => ({ data: undefined }),
}));
vi.mock("@/entities/project", () => ({ useProjects: () => projects }));

import PlanPage from "./PlanPage";

beforeEach(() => save.mockClear());
afterEach(cleanup);

function open(listed: object[]) {
	projects.data = listed;
	render(
		<MemoryRouter>
			<PlanPage />
		</MemoryRouter>,
	);
}

it("saves what is typed into an unplanned field, a half hour and an emptied one too", async () => {
	open([
		{ id: "a", name: "Acme" },
		{ id: "b", name: "Bee" },
		{ id: "c", name: "Cave" },
	]);
	await userEvent.type(screen.getByLabelText("Hours planned for Acme"), "8");
	await userEvent.type(screen.getByLabelText("Hours planned for Bee"), "0.5");
	await userEvent.type(screen.getByLabelText("Hours planned for Cave"), "3");
	await userEvent.clear(screen.getByLabelText("Hours planned for Cave"));
	expect(screen.getByLabelText("Hours planned for Acme")).toHaveDisplayValue("8");
	await userEvent.click(screen.getByRole("button", { name: "Save Plan" }));
	expect(save.mock.calls[0][0].budgets).toEqual([
		{ project_id: "a", planned_hours: 8 },
		{ project_id: "b", planned_hours: 0.5 },
	]);
});

it("offers no plan to save without an active project, and leads to making one", () => {
	open([{ id: "a", name: "Acme", archived: true }]);
	expect(screen.queryByRole("button", { name: "Save Plan" })).not.toBeInTheDocument();
	expect(screen.getByRole("link")).toHaveAttribute("href", "/projects");
});
