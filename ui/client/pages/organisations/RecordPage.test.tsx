/**
 * The record page over one member's slice: the entries as rows, the
 * balance as a sentence, and — since the component is parameterised by
 * the read — the same page says who may read it when the read is refused.
 */
import type { UseQueryResult } from "@tanstack/react-query";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import type { OrgRecord } from "@/entities/organisation";
import { ApiError } from "@/shared/api";
import { RecordPage } from "./RecordPage";

const RECORD: OrgRecord = {
	organisation: { id: "o1", name: "Acme" },
	month: "2026-10",
	projects: [
		{
			project: { id: "p1", name: "Payroll", archived: false, kind: "day_job", color: "#4E93E3" },
			members: [
				{
					userId: "u1",
					name: "Ada",
					sharedFrom: "2026-03-03T23:00:00Z",
					active: true,
					hours: 12.5,
					monthElsewhereOn: [],
					entries: [
						{
							day: "2026-10-02",
							start: "2026-10-02T08:00:00Z",
							end: "2026-10-02T12:30:00Z",
							hours: 4.5,
							note: "Month end",
						},
						{
							day: "2026-10-03",
							start: "2026-10-03T07:00:00Z",
							end: "2026-10-03T15:00:00Z",
							hours: 8,
						},
					],
					absences: [{ date: "2026-10-06", type: "vacation", halfDay: true }],
					hasContract: true,
					balance: {
						asOf: "2026-10-24",
						balance: 4.5,
						opening: 0,
						worked: 100,
						expectedThrough: 95.5,
						adjusted: 0,
					},
					balanceWithheld: false,
					totals: { entries: 40, hours: 300, first: "2026-03-04", last: "2026-10-03" },
				},
			],
		},
	],
};

function asQuery(result: { data?: OrgRecord; error?: unknown }) {
	return () =>
		({ data: result.data, error: result.error ?? null }) as unknown as UseQueryResult<OrgRecord>;
}

function renderPage(variant: "record" | "visible", result: { data?: OrgRecord; error?: unknown }) {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<MemoryRouter initialEntries={[`/organisations/o1/${variant}`]}>
				<Routes>
					<Route
						path="/organisations/:id/:view"
						element={<RecordPage variant={variant} useRecord={asQuery(result)} />}
					/>
				</Routes>
			</MemoryRouter>
		</QueryClientProvider>,
	);
}

afterEach(cleanup);

describe("RecordPage", () => {
	it("draws a member's entries as rows, with the balance as a sentence", () => {
		renderPage("record", { data: RECORD });

		expect(screen.getByRole("heading", { name: "Acme's record" })).toBeInTheDocument();
		const ada = screen.getByRole("region", { name: "Ada" });
		const table = within(ada).getByRole("table", { name: "Entries on Payroll for Ada" });
		// A header row and one per entry.
		expect(within(table).getAllByRole("row")).toHaveLength(3);
		expect(table).toHaveTextContent("Month end");
		// Today's balance, said as today's, with the four terms it is made of.
		expect(ada).toHaveTextContent("Balance today: +4.5 h ahead");
		expect(ada).toHaveTextContent("worked 100 h");
		expect(ada).toHaveTextContent("half day");
	});

	it("says why there is no balance: kept back, or none under a contract that owes no hours", () => {
		const [payroll] = RECORD.projects;
		const without = (balanceWithheld: boolean): OrgRecord => ({
			...RECORD,
			projects: [
				{
					project: payroll!.project,
					members: [{ ...payroll!.members[0]!, balance: undefined, balanceWithheld }],
				},
			],
		});
		renderPage("record", { data: without(true) });
		expect(screen.getByText(/^Balance not shared:/)).toBeInTheDocument();
		cleanup();
		renderPage("record", { data: without(false) });
		expect(screen.getByText("No balance: the contract owes no hours today.")).toBeInTheDocument();
	});

	it("names where hours counted twice are, on both projects", () => {
		const [payroll] = RECORD.projects;
		const ada = payroll!.members[0]!;
		renderPage("record", {
			data: {
				...RECORD,
				projects: [
					{
						...payroll!,
						members: [
							{
								...ada,
								monthElsewhere: 6,
								monthElsewhereOn: [{ projectId: "p2", name: "Training", hours: 6 }],
							},
						],
					},
					{
						project: { id: "p2", name: "Training", archived: false, kind: "side_project" },
						members: [{ ...ada, hours: 8, hasContract: false, balance: undefined }],
					},
				],
			},
		});
		expect(screen.getByRole("region", { name: "Payroll" })).toHaveTextContent(
			/Also counted in this contract .*: Training 6 h\./,
		);
		expect(screen.getByRole("region", { name: "Training" })).toHaveTextContent(
			"The contract on Payroll counts 6 h of these hours, and has them in its month too.",
		);
	});

	it("on /visible, says whose data this is", () => {
		renderPage("visible", { data: RECORD });
		expect(screen.getByRole("heading", { name: "What Acme sees" })).toBeInTheDocument();
		expect(
			screen.getByText(/This is the data Acme holds about you, read through the same query/),
		).toBeInTheDocument();
	});

	it("tells a member who may read the record when the read is refused", () => {
		renderPage("record", { error: new ApiError(403, "Admins only") });
		expect(screen.getByRole("alert")).toHaveTextContent(
			"Owners, admins, managers and viewers only.",
		);
	});
});
