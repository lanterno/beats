import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const post = vi.hoisted(() => vi.fn());
vi.mock("@/shared/api", async (actual) => ({
	...(await actual<typeof import("@/shared/api")>()),
	post,
}));
vi.mock("@/entities/project", async (actual) => ({
	...(await actual<typeof import("@/entities/project")>()),
	useProjects: () => ({ data: [{ id: "p", name: "Platform", color: "#fff", archived: false }] }),
}));
vi.mock("sonner", () => ({ toast: Object.assign(vi.fn(), { error: vi.fn() }) }));

import { QuickLog } from "./QuickLog";

/** A panel above the form, whose read fills it. */
let answer = (_: string) => {};
const Panel = () => {
	const queryFn = () =>
		new Promise<string>((resolve) => {
			answer = resolve;
		});
	return useQuery({ queryKey: ["panel"], queryFn }).data ?? null;
};
const State = () => <output>{JSON.stringify(useLocation().state)}</output>;

function open(state: unknown = null) {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<MemoryRouter initialEntries={[{ pathname: "/app", state }]}>
				<Panel />
				<QuickLog />
				<State />
			</MemoryRouter>
		</QueryClientProvider>,
	);
	return userEvent.setup();
}

beforeEach(() => post.mockReset().mockResolvedValue({}));
afterEach(cleanup);

it("logs on the only project there is, without asking which", async () => {
	const user = open();
	await user.click(screen.getByRole("button", { name: "Quick log" }));
	await user.click(screen.getByRole("button", { name: "Log Session" }));
	expect(post).toHaveBeenCalledWith("/api/beats/", expect.objectContaining({ project_id: "p" }));
	await waitFor(() => expect(screen.getByRole("button", { name: "Quick log" })).toHaveFocus());
});

it("opens for the command palette once, so that a reload does not open it again", async () => {
	open({ logSession: true });
	expect(await screen.findByRole("group", { name: "Log a session" })).toBeInTheDocument();
	expect(screen.getByRole("status")).toHaveTextContent("null");
});

it.each([
	["brings the form back into view once the page above it is read", false, 1],
	["leaves the page where it is when the person has left the form", true, 0],
])("%s", async (_, left, times) => {
	const scrollIntoView = vi.fn();
	Element.prototype.scrollIntoView = scrollIntoView;
	open({ logSession: true });
	await waitFor(() => expect(screen.getByRole("group", { name: "Log a session" })).toHaveFocus());
	expect(scrollIntoView).not.toHaveBeenCalled();
	if (left) (document.activeElement as HTMLElement).blur();
	answer("filled");
	await screen.findByText("filled");
	await new Promise((done) => setTimeout(done, 400));
	expect(scrollIntoView).toHaveBeenCalledTimes(times);
});
