/** East of Greenwich, where local midnight is still the day before in UTC. */
import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { TooltipProvider } from "@/shared/ui";
import { ContributionHeatmap } from "./ContributionHeatmap";

vi.mock("@/entities/session", () => ({
	useHeatmap: () => ({
		data: [{ date: "2026-12-23", total_minutes: 480, session_count: 2, project_count: 1 }],
		isLoading: false,
	}),
}));

const zone = process.env.TZ;
beforeEach(() => {
	process.env.TZ = "Europe/Zurich";
	vi.useFakeTimers({ now: new Date("2026-12-27T09:00:00Z"), toFake: ["Date"] });
});
afterEach(() => {
	cleanup();
	vi.useRealTimers();
	if (zone === undefined) delete process.env.TZ;
	else process.env.TZ = zone;
});

it("draws a day's work, and today's ring, on their own weekdays", () => {
	const { container } = render(
		<TooltipProvider>
			<ContributionHeatmap />
		</TooltipProvider>,
	);
	const row = (selector: string) => {
		const cell = [...container.querySelectorAll(selector)].filter((c) =>
			c.classList.contains("cursor-default"),
		);
		expect(cell).toHaveLength(1);
		const week = cell[0].parentElement as HTMLElement;
		return [...(week.parentElement as HTMLElement).children].indexOf(week);
	};
	// The rows follow the month labels, Monday first.
	expect(row(".bg-success")).toBe(1 + 2);
	expect(row(".ring-accent")).toBe(1 + 6);
});
