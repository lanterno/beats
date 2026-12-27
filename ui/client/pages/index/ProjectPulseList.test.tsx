// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";
import { ProjectPulseList } from "./ProjectPulseList";

const project = (id: string, over: object) => ({
	id,
	name: id,
	color: "#336699",
	archived: false,
	kind: "day_job",
	weeklyMinutes: 0,
	totalMinutes: 0,
	...over,
});

vi.mock("@/entities/project", async () => ({
	...(await vi.importActual<typeof import("@/entities/project")>("@/entities/project")),
	useProjects: () => ({
		data: [
			project("Dock", { contractExpected: 40, contractWorked: 12, balance: 0 }),
			project("Yard", { contractExpected: 40, contractWorked: 0, balance: 0 }),
		],
	}),
}));
vi.mock("@/entities/session", () => ({ useWeeklySessionsByProject: () => ({ data: [] }) }));
vi.mock("@/features/timer", () => ({
	ProjectTimerButton: () => null,
	useTimerControls: () => ({}),
}));

it("greys a project nothing was worked for, and not one whose contract counted hours elsewhere", () => {
	render(
		<MemoryRouter>
			<ProjectPulseList />
		</MemoryRouter>,
	);
	expect(screen.getByText("Yard")).toHaveClass("text-muted-foreground");
	expect(screen.getByText("Dock")).not.toHaveClass("text-muted-foreground");
});
