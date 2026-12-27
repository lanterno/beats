import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { BillingMonth } from "@/entities/billing";
import { MonthTotals } from "./MonthTotals";

afterEach(cleanup);

it("doesn't count hours that have no rate among those with a price", () => {
	const report: BillingMonth = {
		month: "2026-12",
		first: "2026-12-01",
		last: "2026-12-27",
		totals: [
			{
				currency: "EUR",
				minorUnits: 2,
				billableHours: 34.36,
				unpricedHours: 9.48,
				amountMinor: 150_670,
			},
		],
		clients: [],
		unattached: [],
	};
	render(<MonthTotals report={report} current monthName="December" />);
	expect(screen.getByText("24.88 h priced in EUR")).toBeVisible();
});
