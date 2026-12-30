import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ProjectWithDuration } from "@/entities/project";
import { provideSession } from "@/shared/session";
import { readPickerRecents } from "../model/pickerRecents";
import { ProjectPicker } from "./ProjectPicker";

provideSession({
	getToken: () => "stub",
	getUserKey: () => "alice@example.com",
	subscribe: () => () => {},
	clear: () => {},
	signOut: async () => {},
});

function project(overrides: Partial<ProjectWithDuration>): ProjectWithDuration {
	return {
		id: "x",
		name: "x",
		color: "#fff",
		archived: false,
		goalOverrides: [],
		autostartRepos: [],
		totalMinutes: 0,
		weeklyMinutes: 0,
		...overrides,
	} as ProjectWithDuration;
}

const PROJECTS: ProjectWithDuration[] = [
	project({ id: "a", name: "Alpha", description: "first" }),
	project({ id: "b", name: "Beta", description: "second" }),
	project({ id: "g", name: "Gamma" }),
	project({ id: "old", name: "OldProject", archived: true }),
];

describe("ProjectPicker", () => {
	beforeEach(() => {
		window.localStorage.clear();
	});
	afterEach(cleanup);

	it("renders the current selection (color dot + name) and opens the listbox on click", async () => {
		render(<ProjectPicker value="a" onChange={vi.fn()} projects={PROJECTS} />);
		// FF.3: the trigger's accessible name now reflects the selection.
		const trigger = screen.getByRole("button", { name: "Project: Alpha" });
		expect(trigger).toHaveTextContent("Alpha");

		await userEvent.click(trigger);

		expect(screen.getByRole("combobox")).toBeInTheDocument();
		expect(screen.getByRole("listbox")).toBeInTheDocument();
		// The archived project is hidden by default — the visibility filter
		// from P0.3 still applies inside the picker.
		expect(screen.queryByRole("option", { name: /OldProject/ })).not.toBeInTheDocument();
	});

	it("FF.3: the trigger's accessible name reflects the selected project", () => {
		const { rerender } = render(
			<ProjectPicker value={null} onChange={vi.fn()} projects={PROJECTS} />,
		);
		// No selection → bare label.
		expect(screen.getByRole("button", { name: "Project: Select project…" })).toBeInTheDocument();

		// Selection → label : name.
		rerender(<ProjectPicker value="b" onChange={vi.fn()} projects={PROJECTS} />);
		expect(screen.getByRole("button", { name: "Project: Beta" })).toBeInTheDocument();

		// Archived selection is signalled in the accessible name.
		rerender(<ProjectPicker value="old" onChange={vi.fn()} projects={PROJECTS} showArchived />);
		expect(
			screen.getByRole("button", { name: "Project: OldProject (archived)" }),
		).toBeInTheDocument();
	});

	it("FF.3: respects a custom ariaLabel when nothing is selected", () => {
		render(
			<ProjectPicker
				value={null}
				onChange={vi.fn()}
				projects={PROJECTS}
				ariaLabel="Filter by project"
			/>,
		);
		expect(screen.getByRole("button", { name: /^Filter by project: / })).toBeInTheDocument();
	});

	it("FF.3: scrolls the highlighted option into view as the user arrow-keys", async () => {
		// jsdom doesn't implement scrollIntoView; install a spy so we can
		// assert the effect ran on the right node.
		const scrollSpy = vi.fn();
		Element.prototype.scrollIntoView = scrollSpy;

		render(<ProjectPicker value={null} onChange={vi.fn()} projects={PROJECTS} />);
		await userEvent.click(screen.getByRole("button", { name: "Project: Select project…" }));
		// One call on open for the already-highlighted first option.
		const initialCalls = scrollSpy.mock.calls.length;

		fireEvent.keyDown(screen.getByRole("combobox"), { key: "ArrowDown" });
		// A second call now that the highlight moved.
		expect(scrollSpy.mock.calls.length).toBeGreaterThan(initialCalls);
	});

	it("filters as the user types", async () => {
		render(<ProjectPicker value={null} onChange={vi.fn()} projects={PROJECTS} />);
		await userEvent.click(screen.getByRole("button", { name: "Project: Select project…" }));
		const input = screen.getByRole("combobox");
		await userEvent.type(input, "bet");
		// Only Beta is left; Alpha + Gamma are gone.
		expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Beta"]);
	});

	it("ArrowDown / ArrowUp move highlight (aria-activedescendant); Enter selects + closes", async () => {
		const onChange = vi.fn();
		render(<ProjectPicker value={null} onChange={onChange} projects={PROJECTS} />);
		await userEvent.click(screen.getByRole("button", { name: "Project: Select project…" }));
		const input = screen.getByRole("combobox");

		// First option ("Alpha") is highlighted on open.
		const firstOptionId = screen.getAllByRole("option")[0].id;
		expect(input).toHaveAttribute("aria-activedescendant", firstOptionId);

		// ArrowDown → Beta.
		fireEvent.keyDown(input, { key: "ArrowDown" });
		const secondOptionId = screen.getAllByRole("option")[1].id;
		expect(input).toHaveAttribute("aria-activedescendant", secondOptionId);

		// Enter selects Beta and closes.
		fireEvent.keyDown(input, { key: "Enter" });
		expect(onChange).toHaveBeenCalledWith("b");
		expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
	});

	it("Escape closes without selecting", async () => {
		const onChange = vi.fn();
		render(<ProjectPicker value={null} onChange={onChange} projects={PROJECTS} />);
		await userEvent.click(screen.getByRole("button", { name: "Project: Select project…" }));

		fireEvent.keyDown(screen.getByRole("combobox"), { key: "Escape" });
		expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
		expect(onChange).not.toHaveBeenCalled();
	});

	it("records the selection to user-scoped recents", async () => {
		const onChange = vi.fn();
		render(<ProjectPicker value={null} onChange={onChange} projects={PROJECTS} />);

		await userEvent.click(screen.getByRole("button", { name: "Project: Select project…" }));
		await userEvent.click(screen.getByRole("option", { name: /Beta/ }));

		expect(onChange).toHaveBeenCalledWith("b");
		expect(readPickerRecents("alice@example.com")).toEqual(["b"]);
	});

	it("marks an organisation's project with the organisation's name", async () => {
		const projects = [
			...PROJECTS,
			project({
				id: "work",
				name: "Backend",
				organisation: {
					id: "o1",
					name: "Acme",
					sharedFrom: "2026-03-04T00:00:00Z",
					contractManaged: false,
				},
			}),
		];
		render(<ProjectPicker value={null} onChange={vi.fn()} projects={projects} />);
		await userEvent.click(screen.getByRole("button", { name: "Project: Select project…" }));

		expect(screen.getByRole("option", { name: /Backend/ })).toHaveTextContent("Acme");
		expect(screen.getByRole("option", { name: /Alpha/ })).not.toHaveTextContent("Acme");
	});

	it("surfaces archived rows when showArchived=true", async () => {
		render(<ProjectPicker value={null} onChange={vi.fn()} projects={PROJECTS} showArchived />);
		await userEvent.click(screen.getByRole("button", { name: "Project: Select project…" }));
		const row = screen.getByRole("option", { name: /OldProject/ });
		expect(row).toBeInTheDocument();
		// The Archived chip is rendered inline so an SR user knows the row's state.
		expect(row).toHaveTextContent("Archived");
	});
});
