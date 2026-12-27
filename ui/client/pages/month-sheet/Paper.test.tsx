// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { MonthSheet } from "@/entities/month-sheet";
import { Paper } from "./Paper";

const sheet: MonthSheet = {
	project_id: "quay",
	project: "Quay",
	organisation: "Harbour Works",
	user_id: "u1",
	person: "Nadia",
	timezone: "Europe/Berlin",
	month: "2026-03",
	first: "2026-03-01",
	last: "2026-03-31",
	brought_forward: null,
	expected: null,
	worked: 24,
	worked_elsewhere: 0,
	adjusted: 0,
	holidays: 0,
	absence_days: 0,
	carried_forward: null,
	counted_by: [],
	days: [],
};

const printed = (over: Partial<MonthSheet>) =>
	render(<Paper sheet={{ ...sheet, ...over }} person="Nadia" madeWith={false} />);

afterEach(cleanup);

describe("a sheet whose hours are on another one too", () => {
	const by = { project_id: "dock", name: "Dock" };

	it("says whose, so that nobody pays both", () => {
		printed({ counted_by: [{ ...by, hours: 24 }] });
		expect(
			screen.getByText(
				/These hours are counted in the contract on Dock, and are on its sheet too\./,
			),
		).toBeInTheDocument();
	});

	it("says how many where only some are, of each contract that counts any, and nothing where none is", () => {
		const crane = { project_id: "crane", name: "Crane", hours: 2 };
		printed({ counted_by: [{ ...by, hours: 9.5 }, crane] });
		expect(
			screen.getByText(/2\.00 of these hours are counted in the contract on Crane/),
		).toBeInTheDocument();
		expect(
			screen.getByText(
				/9\.50 of these hours are counted in the contract on Dock, and are on its sheet too\./,
			),
		).toBeInTheDocument();
		cleanup();
		printed({ counted_by: [] });
		expect(screen.queryByText(/on its sheet too/)).not.toBeInTheDocument();
	});

	it("has a line for the hours in its own balance, which the total alone does not add up to", () => {
		const line = () => screen.queryByRole("row", { name: /^Of these, in this balance/ });
		printed({ counted_by: [{ ...by, hours: 9.5 }], expected: 18, carried_forward: -3.5 });
		expect(line()).toHaveTextContent("14.50");
		cleanup();
		// No balance here, nothing to explain.
		printed({ counted_by: [{ ...by, hours: 9.5 }] });
		expect(line()).toBeNull();
	});
});
