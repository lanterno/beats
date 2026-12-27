/**
 * The employer's managed-contract dialog (#349). What is worth pinning here
 * is the rule the API does not enforce: terms are editable only where the
 * organisation manages the contract, because on an unmanaged assignment they
 * are the member's own and writing them from here would be the silent
 * recomputation decision 21 forbids. The rest — that a term write carries
 * the whole contract and keeps management on — is the shape a 409 or a lost
 * holiday list would come from.
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ApiContract } from "@/shared/api";
import { ManagedContractDialog } from "./ManagedContractDialog";

const { state, setContract, adjust, regionCalendar, balancesUnder } = vi.hoisted(() => ({
	regionCalendar: vi.fn((_country: string, _subdivision: string, _years: number[]) => ({
		status: "success",
		holidays: new Map([
			["2026-05-01", "Labour Day"],
			["2026-12-25", "Christmas Day"],
		]),
	})),
	state: {
		data: undefined as unknown,
		error: null as unknown,
		fresh: true,
		balances: undefined as unknown,
	},
	balancesUnder: vi.fn(),
	setContract: vi.fn(),
	adjust: vi.fn(async () => {}),
}));

vi.mock("@/entities/project/api", async () => ({
	...(await vi.importActual<object>("@/entities/project/api")),
	useHolidayRegions: () => ({ data: undefined }),
	useRegionCalendar: regionCalendar,
	useRecordAdjustment: () => ({ mutateAsync: vi.fn() }),
	useRemoveAdjustment: () => ({ mutateAsync: vi.fn() }),
}));

vi.mock("@/entities/organisation", async () => {
	const actual =
		await vi.importActual<typeof import("@/entities/organisation")>("@/entities/organisation");
	return {
		...actual,
		useManagedContract: () => ({
			data: state.data,
			error: state.error,
			isFetchedAfterMount: state.fresh,
		}),
		useReachBalances: (_org: string, _project: string, _user: string, reach: unknown) => {
			balancesUnder(reach);
			return { data: reach === undefined ? undefined : state.balances };
		},
		useAdjustManagedBalance: () => ({ mutateAsync: adjust }),
		useMembership: () => ({
			data: { organisation: { name: "Acme", holidayCountry: "DE", holidaySubdivision: "BY" } },
		}),
		useSetManagedContract: () => ({ isPending: false, mutate: setContract }),
	};
});

/** A contract as the wire carries it: two terms, a region, a company day. */
function wireContract(): ApiContract {
	return {
		terms: [
			{
				effective_from: "2026-01-01",
				schedule_type: "full_time",
				full_time_hours: 40,
				percentage: 1,
				weekly_hours: null,
				note: null,
			},
			{
				effective_from: "2026-06-01",
				schedule_type: "part_time",
				full_time_hours: 40,
				percentage: 0.8,
				weekly_hours: null,
				note: null,
			},
		],
		holiday_country: "DE",
		holiday_subdivision: "BY",
		opening_balance_hours: 12,
		ended_on: null,
		company_holidays: [{ date: "2026-12-24", name: "Christmas Eve" }],
		holidays_not_given: ["2026-05-01"],
		vacation: null,
	};
}

function renderDialog() {
	const onClose = vi.fn();
	render(
		<ManagedContractDialog
			organisationId="o1"
			projectId="p1"
			projectName="Platform"
			userId="u1"
			memberName="Mina"
			onClose={onClose}
		/>,
	);
	return onClose;
}

afterEach(() => {
	cleanup();
	setContract.mockReset();
	state.data = undefined;
	state.error = null;
	state.fresh = true;
	state.balances = undefined;
	balancesUnder.mockReset();
});

describe("ManagedContractDialog", () => {
	it("offers no term editing while the contract is the member's own", () => {
		state.data = { projectId: "p1", userId: "u1", managed: false, contract: wireContract() };
		renderDialog();

		expect(screen.getByText(/A contract with 2 dated terms is on record\./)).toBeTruthy();
		expect(screen.queryByText("Change contract from…")).toBeNull();
		expect(screen.getByText(/Terms are the member's own while it is unmanaged/)).toBeTruthy();
	});

	it("offers no write over a cached contract until it has been read again", () => {
		// A save sends the whole contract, so a day given to everybody since would go.
		state.data = { projectId: "p1", userId: "u1", managed: true, contract: wireContract() };
		state.fresh = false;
		renderDialog();

		expect(screen.getByText("Loading…")).toBeInTheDocument();
		expect(screen.queryByRole("button", { name: "Holidays…" })).toBeNull();
	});

	it("lists the terms with the one in force once the organisation manages it", () => {
		state.data = { projectId: "p1", userId: "u1", managed: true, contract: wireContract() };
		// Between the two terms, so "in force" is January's and not simply the
		// last row — which is what it would be on any date after June.
		vi.useFakeTimers();
		vi.setSystemTime(new Date("2026-03-15T10:00:00Z"));
		try {
			renderDialog();

			expect(screen.getByText("Change contract from…")).toBeTruthy();
			const inForce = screen.getByText("(in force)").closest("li");
			expect(inForce?.textContent).toContain("Jan 1, 2026");
		} finally {
			vi.useRealTimers();
		}
	});

	it("says that a contract has ended, and calls none of its terms in force", () => {
		const contract = { ...wireContract(), ended_on: "2026-07-31" };
		state.data = { projectId: "p1", userId: "u1", managed: true, contract };
		vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-08-15T10:00:00Z") });
		try {
			renderDialog();
			expect(screen.getByText(/It ended on Jul 31, 2026\./)).toBeInTheDocument();
			expect(screen.queryByText("(in force)")).toBeNull();
		} finally {
			vi.useRealTimers();
		}
	});

	it("keeps the rest of the contract when a term is removed", async () => {
		state.data = { projectId: "p1", userId: "u1", managed: true, contract: wireContract() };
		renderDialog();

		fireEvent.click(screen.getByLabelText("Remove the term from Jun 1, 2026"));

		await waitFor(() => expect(setContract).toHaveBeenCalled());
		const [args] = setContract.mock.calls[0];
		expect(args.managed).toBe(true);
		// June's term goes; January's stays.
		expect(args.contract.terms).toHaveLength(1);
		expect(args.contract.terms[0].effective_from).toBe("2026-01-01");
		// The holiday lists and the opening balance ride along: the member's
		// form owns them, and a write that dropped them would clear them.
		expect(args.contract.company_holidays).toEqual([{ date: "2026-12-24", name: "Christmas Eve" }]);
		expect(args.contract.holidays_not_given).toEqual(["2026-05-01"]);
		expect(args.contract.opening_balance_hours).toBe(12);
		expect(args.contract.holiday_country).toBe("DE");
	});

	it("sets up the first contract, in the organisation's region", async () => {
		state.data = { projectId: "p1", userId: "u1", managed: true, contract: null };
		renderDialog();

		fireEvent.click(screen.getByRole("button", { name: "Set up the contract…" }));
		fireEvent.change(screen.getByLabelText(/^Full-time/, { selector: "input[type=number]" }), {
			target: { value: "40" },
		});
		fireEvent.click(screen.getByRole("button", { name: "Save contract" }));

		await waitFor(() => expect(setContract).toHaveBeenCalled());
		const [args] = setContract.mock.calls[0];
		expect(args.managed).toBe(true);
		expect(args.contract.terms).toHaveLength(1);
		expect(args.contract.holiday_country).toBe("DE");
		expect(args.contract.holiday_subdivision).toBe("BY");
	});

	it("changes what is around the terms and leaves the terms and holiday lists alone", async () => {
		const stored = wireContract();
		state.data = { projectId: "p1", userId: "u1", managed: true, contract: stored };
		renderDialog();

		fireEvent.click(screen.getByRole("button", { name: "Region, balance, vacation and end…" }));
		fireEvent.change(screen.getByLabelText("Opening balance (hours)"), { target: { value: "3" } });
		fireEvent.click(screen.getByRole("button", { name: "Save contract" }));

		await waitFor(() => expect(setContract).toHaveBeenCalled());
		const [args] = setContract.mock.calls[0];
		expect(args.contract.opening_balance_hours).toBe(3);
		expect(args.contract.terms.map((t: { effective_from: string }) => t.effective_from)).toEqual([
			"2026-01-01",
			"2026-06-01",
		]);
		expect(args.contract.company_holidays).toEqual(stored.company_holidays);
		expect(args.contract.holidays_not_given).toEqual(stored.holidays_not_given);
	});

	it("edits the holidays over the region's calendar, and sends the rest as it was", async () => {
		vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-03-15T10:00:00Z") });
		try {
			const stored = wireContract();
			state.data = { projectId: "p1", userId: "u1", managed: true, contract: stored };
			renderDialog();

			fireEvent.click(screen.getByRole("button", { name: "Holidays…" }));
			expect(regionCalendar).toHaveBeenLastCalledWith("DE", "BY", [2026]);
			const dialog = within(screen.getByRole("dialog", { name: "Holidays" }));
			// Given or not is the contract's to say: Labour Day is marked, Christmas is not.
			expect(dialog.getByRole("checkbox", { name: /Labour Day/ })).not.toBeChecked();
			expect(dialog.getByRole("checkbox", { name: /Christmas Day/ })).toBeChecked();

			fireEvent.click(dialog.getByRole("checkbox", { name: /Labour Day/ }));
			fireEvent.click(dialog.getByRole("button", { name: "Add a day" }));
			fireEvent.change(dialog.getByLabelText("Company holiday 2: date"), {
				target: { value: "2026-12-31" },
			});
			fireEvent.change(dialog.getByLabelText("Company holiday 2: name"), {
				target: { value: "New Year's Eve" },
			});
			fireEvent.click(dialog.getByRole("button", { name: "Save" }));

			const [args] = setContract.mock.calls[0];
			expect(args).toMatchObject({ projectId: "p1", userId: "u1", managed: true });
			expect(args.contract).toEqual({
				...stored,
				company_holidays: [
					{ date: "2026-12-24", name: "Christmas Eve" },
					{ date: "2026-12-31", name: "New Year's Eve" },
				],
				holidays_not_given: [],
			});
		} finally {
			vi.useRealTimers();
		}
	});

	it("offers no holidays without a contract, or while the member holds it", () => {
		state.data = { projectId: "p1", userId: "u1", managed: true, contract: null };
		renderDialog();
		expect(screen.queryByRole("button", { name: "Holidays…" })).toBeNull();
		cleanup();
		state.data = { projectId: "p1", userId: "u1", managed: false, contract: wireContract() };
		renderDialog();
		expect(screen.queryByRole("button", { name: "Holidays…" })).toBeNull();
	});

	it("pays hours out of the balance through the organisation's own route", async () => {
		state.data = { projectId: "p1", userId: "u1", managed: true, contract: wireContract() };
		renderDialog();

		fireEvent.click(screen.getByRole("button", { name: "Adjust balance…" }));
		const dialog = within(screen.getByRole("dialog", { name: "Adjust balance" }));
		fireEvent.change(dialog.getByLabelText("Hours"), { target: { value: "5" } });
		fireEvent.click(dialog.getByRole("button", { name: "Save" }));

		await waitFor(() =>
			expect(adjust).toHaveBeenCalledWith({
				projectId: "p1",
				userId: "u1",
				input: expect.objectContaining({ kind: "delta", hours: -5 }),
			}),
		);
	});

	it("stays open once the contract is taken, to write it", () => {
		state.data = { projectId: "p1", userId: "u1", managed: false, contract: null };
		const onClose = renderDialog();
		setContract.mockImplementation((_args, { onSuccess }) => onSuccess());

		fireEvent.click(screen.getByLabelText("Managed by the organisation"));
		fireEvent.click(screen.getByRole("button", { name: "Save" }));

		expect(setContract).toHaveBeenCalled();
		expect(onClose).not.toHaveBeenCalled();
	});

	it("refuses to remove the last term, since a contract needs one", () => {
		const one = wireContract();
		one.terms = [one.terms[0]];
		state.data = { projectId: "p1", userId: "u1", managed: true, contract: one };
		renderDialog();

		const remove = screen.getByLabelText(/Remove the term from/, { selector: "button" });
		expect(remove.hasAttribute("disabled")).toBe(true);
	});

	it("stops offering term edits once the toggle says the pen goes back", () => {
		state.data = { projectId: "p1", userId: "u1", managed: true, contract: wireContract() };
		renderDialog();
		expect(screen.getByText("Change contract from…")).toBeTruthy();

		fireEvent.click(screen.getByLabelText("Managed by the organisation"));

		expect(screen.queryByText("Change contract from…")).toBeNull();
	});

	it("says what to do first when there is no contract to manage", () => {
		state.data = { projectId: "p1", userId: "u1", managed: false, contract: null };
		renderDialog();

		expect(screen.getByText("No contract is on record.")).toBeTruthy();
		expect(screen.queryByText("Change contract from…")).toBeNull();
	});
});

describe("which hours the contract counts", () => {
	const all = () => screen.getByRole("radio", { name: "All of Acme's projects" });
	const own = () => screen.getByRole("radio", { name: "Only Platform" });
	const save = () => fireEvent.click(screen.getByRole("button", { name: "Save" }));
	const show = (data: object) => {
		state.data = { projectId: "p1", userId: "u1", managed: true, reach: null, ...data };
		renderDialog();
	};
	const setUp = () => {
		fireEvent.click(screen.getByRole("button", { name: "Set up the contract…" }));
		fireEvent.change(screen.getByLabelText(/^Full-time/, { selector: "input[type=number]" }), {
			target: { value: "40" },
		});
		fireEvent.click(screen.getByRole("button", { name: "Save contract" }));
	};

	beforeEach(() => {
		vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-03-15T10:00:00Z") });
	});
	afterEach(() => {
		vi.useRealTimers();
	});

	it("is all projects from the first day for a contract still to be written", () => {
		show({ contract: null });
		expect(all()).toBeChecked();
		setUp();
		expect(setContract.mock.calls[0][0].reach).toEqual({});
	});

	it("is this project alone where another contract counts them all, and says which", () => {
		show({ contract: null, reachTakenBy: { name: "Harbour Books", fromDay: "2026-02-02" } });
		expect(all()).toBeDisabled();
		expect(all()).toHaveAccessibleDescription(
			/The contract on Harbour Books counts the hours on all projects from Feb 2, 2026/,
		);
		setUp();
		expect(setContract.mock.calls[0][0].reach).toBeNull();
	});

	it("is all projects from today for a contract taken over from the member", () => {
		show({ managed: false, contract: wireContract() });
		expect(screen.queryByRole("radio")).toBeNull();
		fireEvent.click(screen.getByLabelText("Managed by the organisation"));
		expect(screen.getByLabelText("From")).toHaveValue("2026-03-15");
		// From today on nothing that was counted changes.
		expect(screen.queryByText(/This changes the balance/)).toBeNull();
		save();
		expect(setContract.mock.calls[0][0]).toMatchObject({
			managed: true,
			reach: { fromDay: "2026-03-15" },
		});
	});

	it("shows what is stored on a managed contract, and sends it with no other change", () => {
		show({ contract: wireContract() });
		expect(own()).toBeChecked();
		expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
		fireEvent.click(screen.getByLabelText("Remove the term from Jun 1, 2026"));
		expect(setContract.mock.calls[0][0].reach).toBeUndefined();
	});

	it("says since when a pick changes the balance, and holds Save on an emptied day", () => {
		show({ contract: wireContract(), reach: { fromDay: "2026-03-01" } });
		const from = screen.getByLabelText("From");
		fireEvent.change(from, { target: { value: "" } });
		expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();

		// The contract's first day is sent as such, wherever it moves later.
		fireEvent.change(from, { target: { value: "2026-01-01" } });
		expect(screen.getByText(/This changes the balance from Jan 1, 2026 on/)).toBeInTheDocument();
		save();
		expect(setContract.mock.calls[0][0].reach).toEqual({});

		fireEvent.click(own());
		expect(screen.getByText(/This changes the balance from Mar 1, 2026 on/)).toBeInTheDocument();
		save();
		expect(setContract.mock.calls[1][0].reach).toBeNull();
	});

	it("says what a pick does to today's balance, and asks only about a whole one", () => {
		state.balances = { current: -3.5, chosen: 12 };
		show({ contract: wireContract(), reach: { fromDay: "2026-03-01" } });
		expect(balancesUnder).not.toHaveBeenCalledWith(expect.anything());
		expect(screen.queryByText(/Today's balance/)).toBeNull();

		fireEvent.click(own());
		expect(balancesUnder).toHaveBeenLastCalledWith(null);
		expect(screen.getByText("Today's balance goes from −3.5 h to +12.0 h.")).toBeInTheDocument();

		fireEvent.click(all());
		fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-02-01" } });
		expect(balancesUnder).toHaveBeenLastCalledWith({ fromDay: "2026-02-01" });
		fireEvent.change(screen.getByLabelText("From"), { target: { value: "" } });
		expect(balancesUnder).toHaveBeenLastCalledWith(undefined);
	});

	it("says a balance that stays, a final one, and nothing where the record shows none", () => {
		const over = { ...wireContract(), ended_on: "2026-03-10" };
		state.balances = { current: 2, chosen: 2.04 };
		show({ contract: over, reach: {} });
		fireEvent.click(own());
		expect(screen.getByText("The final balance stays at +2.0 h.")).toBeInTheDocument();
		cleanup();

		state.balances = { current: null, chosen: null };
		show({ contract: over, reach: {} });
		fireEvent.click(own());
		expect(screen.queryByText(/balance (stays|goes)/)).toBeNull();
	});

	it("puts the stored day back when all projects are picked again", () => {
		show({ contract: wireContract(), reach: { fromDay: "2026-03-01" } });
		fireEvent.click(own());
		fireEvent.click(all());
		expect(screen.getByLabelText("From")).toHaveValue("2026-03-01");
		expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
	});

	it("says that a term without weekly hours counts none elsewhere, and moves no balance", () => {
		const objective = { effective_from: "2026-01-01", schedule_type: "objective" };
		show({ contract: { ...wireContract(), terms: [objective] } });
		fireEvent.click(all());
		fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-02-01" } });
		expect(screen.getByText(/only those on Platform count/)).toBeInTheDocument();
		expect(screen.queryByText(/This changes the balance/)).toBeNull();
	});

	it("sends no choice when the contract is handed back", () => {
		show({ contract: wireContract(), reach: {} });
		fireEvent.click(own());
		fireEvent.click(screen.getByLabelText("Managed by the organisation"));
		save();
		expect(setContract.mock.calls[0][0]).toMatchObject({ managed: false });
		expect(setContract.mock.calls[0][0].reach).toBeUndefined();
	});
});
