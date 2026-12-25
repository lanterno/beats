/**
 * The project page's end of the Holidays dialog: it reads the project's own
 * calendar with the days not given in it, without which a mark could not be
 * taken back, and closes once the member's contract is saved.
 */
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import type { Contract } from "@/entities/project";
import { ProjectHolidaysDialog } from "./ProjectHolidaysDialog";

const { mutate } = vi.hoisted(() => ({ mutate: vi.fn() }));

vi.mock("@/entities/project/api", async () => ({
	...(await vi.importActual<object>("@/entities/project/api")),
	useHolidayRegions: () => ({ data: undefined }),
	useUpdateContract: () => ({ mutate, isPending: false }),
	useProjectHolidays: (_id: string, year: number, options: { includeNotGiven?: boolean }) => ({
		data:
			year === 2026 && options.includeNotGiven
				? [{ date: "2026-12-25", name: "Christmas Day", source: "region", given: false }]
				: [],
		isLoading: false,
		error: null,
	}),
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn() } }));

const CONTRACT: Contract = {
	terms: [
		{ effectiveFrom: "2026-01-05", scheduleType: "full_time", fullTimeHours: 42, percentage: 1 },
	],
	holidayCountry: "CH",
	openingBalanceHours: 3,
	companyHolidays: [{ date: "2027-12-24", name: "Christmas Eve" }],
	holidaysNotGiven: ["2026-12-25"],
};

afterEach(cleanup);

it("takes a mark back on the member's own contract, and closes once it is saved", async () => {
	const onClose = vi.fn();
	render(
		<ProjectHolidaysDialog
			project={{ id: "p1", contract: CONTRACT }}
			todayIso="2026-09-10"
			onClose={onClose}
		/>,
	);

	await userEvent.click(screen.getByRole("checkbox", { name: /Christmas Day/ }));
	await userEvent.click(screen.getByRole("button", { name: "Save" }));

	const [sent, { onSuccess }] = mutate.mock.calls[0];
	expect(sent).toMatchObject({
		projectId: "p1",
		contract: {
			opening_balance_hours: 3,
			company_holidays: [{ date: "2027-12-24", name: "Christmas Eve" }],
			holidays_not_given: [],
		},
	});
	expect(onClose).not.toHaveBeenCalled();
	onSuccess();
	expect(onClose).toHaveBeenCalled();
});
