import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { termFormDefaults } from "../model";
import { ContractTermDialog } from "./ContractTermDialog";

// On an organisation's project its deciders read the whole contract, each
// term's note with it (docs/organisations.md, decisions 1 and 32).

afterEach(cleanup);

function renderDialog(noteReader?: string, takenDates: string[] = []) {
	render(
		<ContractTermDialog
			title="Edit term"
			initial={termFormDefaults(undefined, { effectiveFrom: "2026-12-07" })}
			takenDates={takenDates}
			submitting={false}
			onClose={vi.fn()}
			onSave={vi.fn()}
			noteReader={noteReader}
		/>,
	);
}

describe("ContractTermDialog", () => {
	it("says who reads the note on an organisation's project, on the input itself", () => {
		renderDialog("Acme");
		const marker = screen.getByText("Acme can read this note");
		expect(screen.getByLabelText("Note (optional)").getAttribute("aria-describedby")).toBe(
			marker.id,
		);
	});

	it("says what the date starts on the contract's first term alone", () => {
		const says = /The day the balance starts/;
		renderDialog(undefined, ["2027-03-01"]);
		const hint = screen.getByText(says);
		const date = screen.getByLabelText("From");
		expect(date.getAttribute("aria-describedby")).toBe(hint.id);

		// Moved past the other term it is a change of contract, and its real date.
		fireEvent.change(date, { target: { value: "2027-06-01" } });
		expect(screen.queryByText(says)).toBeNull();
	});

	it("says nothing on a personal project", () => {
		renderDialog();
		expect(screen.queryByText(/can read this note/)).toBeNull();
		expect(screen.getByLabelText("Note (optional)").getAttribute("aria-describedby")).toBeNull();
	});
});
