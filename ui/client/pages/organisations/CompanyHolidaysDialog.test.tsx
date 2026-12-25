/**
 * One list of company holidays for a whole project: what goes out is what was
 * changed and nothing else, since everything sent is written on every contract;
 * how many people it is for and who is left out is said first; and a refusal
 * stays in the dialog with the rows as they were.
 */
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { CompanyHolidays } from "@/entities/organisation";
import { ApiError } from "@/shared/api";
import { CompanyHolidaysDialog } from "./CompanyHolidaysDialog";

const { state, mutate } = vi.hoisted(() => ({
	state: { years: {} as Record<number, unknown>, error: null as unknown },
	mutate: vi.fn(),
}));

vi.mock("@/entities/organisation", async () => ({
	...(await vi.importActual<object>("@/entities/organisation")),
	useCompanyHolidays: (_org: string, _project: string, year: number) => ({
		data: state.error ? undefined : state.years[year],
		error: state.error,
	}),
	useSetCompanyHolidays: () => ({ mutate, isPending: false }),
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn() } }));

const EVE = { date: "2026-12-24", name: "Christmas Eve" };
const SILVESTER = { date: "2026-12-31", name: "New Year's Eve" };
const BRIDGE = { date: "2026-05-15", name: "Bridge day" };

function common(over: Partial<CompanyHolidays> = {}): CompanyHolidays {
	return { days: [], people: 3, leftOut: [], ...over };
}

function renderDialog() {
	const onClose = vi.fn();
	render(
		<CompanyHolidaysDialog
			organisationId="o1"
			projectId="p1"
			projectName="Platform"
			onClose={onClose}
		/>,
	);
	return onClose;
}

const dialog = () => within(screen.getByRole("dialog"));
const click = (name: string | RegExp) => fireEvent.click(dialog().getByRole("button", { name }));
const type = (label: string, value: string) =>
	fireEvent.change(dialog().getByLabelText(label), { target: { value } });

beforeEach(() => {
	vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-09-10T10:00:00Z") });
	state.years = { 2026: common({ days: [BRIDGE, EVE, SILVESTER] }), 2027: common() };
	state.error = null;
	mutate.mockReset();
});
afterEach(() => {
	cleanup();
	vi.useRealTimers();
});

describe("CompanyHolidaysDialog", () => {
	it("sends the days added, renamed and moved, the dates left behind, and no day untouched", () => {
		renderDialog();
		type("Company holiday 1: date", "2026-05-22"); // the bridge day moves
		type("Company holiday 2: name", "Half the office");
		click("Add a day");
		type("Company holiday 4: date", "2026-06-05");
		type("Company holiday 4: name", " Summer party ");
		click("Save 2026 for 3 people");

		expect(mutate.mock.calls[0][0]).toEqual({
			projectId: "p1",
			year: 2026,
			days: [
				{ date: "2026-05-22", name: "Bridge day" },
				{ date: "2026-12-24", name: "Half the office" },
				{ date: "2026-06-05", name: "Summer party" },
			],
			remove: ["2026-05-15"],
		});
	});

	it("sends a row removed as a date to take away, and one put back on it as a name", () => {
		renderDialog();
		click("Remove company holiday 1");
		click("Remove company holiday 1");
		click("Add a day");
		type("Company holiday 2: date", EVE.date);
		type("Company holiday 2: name", "Office closed");
		click(/^Save/);

		expect(mutate.mock.calls[0][0]).toMatchObject({
			days: [{ date: EVE.date, name: "Office closed" }],
			remove: [BRIDGE.date],
		});
	});

	it("has nothing to save until something changed", () => {
		renderDialog();
		expect(dialog().getByRole("button", { name: /^Save/ })).toBeDisabled();
	});

	it("refuses a row that names no day of the year shown before sending anything", () => {
		renderDialog();
		type("Company holiday 1: date", "2027-05-14");
		type("Company holiday 2: name", "  ");
		type("Company holiday 3: date", EVE.date);
		click(/^Save/);

		expect(mutate).not.toHaveBeenCalled();
		expect(dialog().getByText("Enter a date in 2026")).toBeInTheDocument();
		expect(dialog().getByText("Name the day")).toBeInTheDocument();
		expect(dialog().getByText("Another company holiday is on this day")).toBeInTheDocument();
	});

	it("names who is left out and why", () => {
		state.years[2026] = common({
			leftOut: [
				{ name: "Nour", hasContract: true },
				{ name: "Lina", hasContract: false },
				{ name: "Omar", hasContract: true },
			],
		});
		renderDialog();
		expect(
			dialog().getByText(
				"Left out: Nour and Omar, whose contracts the organisation does not manage; Lina, who has no contract.",
			),
		).toBeInTheDocument();
	});

	it("offers no day to add where there is nobody to give it to", () => {
		state.years[2026] = common({ people: 0, leftOut: [{ name: "Nour", hasContract: true }] });
		renderDialog();
		expect(dialog().queryByRole("button", { name: "Add a day" })).toBeNull();
		expect(dialog().getByText(/^Left out: Nour, whose contract /)).toBeInTheDocument();
	});

	it("keeps a refusal and the rows it was about in the dialog", () => {
		mutate.mockImplementation((_input, { onError }) =>
			onError(new ApiError(409, "A contract has room for 400 company holidays")),
		);
		const onClose = renderDialog();
		type("Company holiday 1: name", "Long weekend");
		click(/^Save/);

		expect(dialog().getByRole("alert")).toHaveTextContent("room for 400 company holidays");
		expect(dialog().getByLabelText("Company holiday 1: name")).toHaveValue("Long weekend");
		expect(onClose).not.toHaveBeenCalled();
	});

	it("shows another year still to save once one is saved, and closes after the last", () => {
		mutate.mockImplementation((_input, { onSuccess }) => onSuccess(3));
		const onClose = renderDialog();
		type("Company holiday 1: name", "Long weekend");
		click("Next year");
		click("Add a day");
		type("Company holiday 1: date", "2027-12-24");
		type("Company holiday 1: name", "Christmas Eve");
		click("Save 2027 for 3 people");

		expect(onClose).not.toHaveBeenCalled();
		expect(dialog().getByLabelText("Company holiday 1: name")).toHaveValue("Long weekend");
		click("Save 2026 for 3 people");
		expect(onClose).toHaveBeenCalled();
	});

	it("says which other year has changes to save, and offers no plain Close over them", () => {
		renderDialog();
		click("Next year");
		// The dialog's own × is a Close as well.
		expect(dialog().getAllByRole("button", { name: "Close" })).toHaveLength(2);
		click("Previous year");
		type("Company holiday 1: name", "Long weekend");
		click("Next year");

		expect(dialog().getByText("Not saved yet: your changes for 2026.")).toBeInTheDocument();
		expect(dialog().getByRole("button", { name: "Cancel" })).toBeInTheDocument();
		expect(dialog().getAllByRole("button", { name: "Close" })).toHaveLength(1);
	});

	it("says an API without the route has none of this yet", () => {
		state.error = new ApiError(404, "Not Found", "NOT_FOUND");
		renderDialog();
		expect(dialog().getByRole("alert")).toHaveTextContent("not available yet");
		cleanup();
		state.error = new ApiError(404, "Organisation not found", "ORGANISATION_NOT_FOUND");
		renderDialog();
		expect(dialog().getByRole("alert")).toHaveTextContent("Organisation not found");
	});
});
