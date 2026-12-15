/**
 * The page an assistant's link opens. What is pinned is what could have the
 * person approve something they did not see, approve twice, or be told a thing
 * was written when it was not: the page goes by the request's own state, so
 * each case is the API's answers and the words that must follow from them.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, post };
});

import { ApiError } from "@/shared/api";
import AssistantRequestPage from "./AssistantRequestPage";

const PATH = "/api/assistant-requests/r1";

const request = (over: object = {}) => ({
	id: "r1",
	assistant: "Claude Code",
	kind: "session.log",
	state: "pending",
	written: [],
	at: "2026-12-15T10:00:00Z",
	decided_at: null,
	expires_at: "2026-12-16T10:00:00Z",
	session: {
		project_id: "a",
		start: "2026-12-14T12:00:00Z",
		end: "2026-12-14T13:30:00Z",
		overlaps: [],
	},
	days_off: null,
	plan: null,
	...over,
});

const approved = (over: object = {}) =>
	request({ state: "approved", written: ["s1"], decided_at: "2026-12-15T11:00:00Z", ...over });

const daysOff = {
	kind: "day_off.mark",
	session: null,
	days_off: {
		project_id: "a",
		start: "2026-12-21",
		end: "2026-12-23",
		days: ["2026-12-21", "2026-12-22", "2026-12-23"],
		type: "vacation",
		half_day: false,
	},
};

/** What the API holds, read by every GET. */
let stored: () => object;

beforeEach(() => {
	vi.clearAllMocks();
	stored = () => request();
	get.mockImplementation(async (path: string) => {
		if (path === PATH) return stored();
		if (path.includes("archived=true")) return [];
		return [
			{ id: "a", name: "Acme", archived: false },
			{ id: "b", name: "Beta", archived: false },
		];
	});
});
afterEach(cleanup);

function open() {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	render(
		<QueryClientProvider client={client}>
			<MemoryRouter initialEntries={["/assistant-requests/r1"]}>
				<Routes>
					<Route path="/assistant-requests/:id" element={<AssistantRequestPage />} />
				</Routes>
			</MemoryRouter>
		</QueryClientProvider>,
	);
}

const approve = () => screen.findByRole("button", { name: "Approve" });
const noButtons = () => expect(screen.queryByRole("button")).toBeNull();
const readsOfProjects = () =>
	get.mock.calls.filter(([path]) => path !== PATH && !path.includes("archived=true")).length;

describe("approving", () => {
	it("sends one approval for a double click, says what happened, and reads the app's figures again", async () => {
		post.mockImplementation(async () => {
			stored = () => approved();
			return approved();
		});
		open();
		const button = await approve();
		expect(screen.getByRole("heading")).toHaveTextContent(
			"Claude Code asks to add a session on Acme",
		);
		const before = readsOfProjects();
		fireEvent.click(button);
		fireEvent.click(button);

		expect(await screen.findByRole("status")).toHaveTextContent("and it's written");
		expect(screen.getByText("You can go back to Claude Code now.")).toBeTruthy();
		expect(screen.getByRole("link", { name: "Open the week" })).toHaveAttribute(
			"href",
			"/project/a?week=2026-12-14",
		);
		noButtons();
		expect(post.mock.calls).toEqual([[`${PATH}/approve`]]);
		await waitFor(() => expect(readsOfProjects()).toBeGreaterThan(before));
	});

	it("says where an assistant that named itself comes from", async () => {
		stored = () => request({ client_domain: "tool.example" });
		open();
		await approve();
		expect(screen.getByText("tool.example")).toBeTruthy();
	});

	it("gives a refusal in the API's words, and can be tried again", async () => {
		post.mockRejectedValue(new ApiError(409, "December 2026 is approved", "PERIOD_APPROVED"));
		open();
		fireEvent.click(await approve());

		expect(await screen.findByRole("alert")).toHaveTextContent("December 2026 is approved");
		expect(await approve()).toBeEnabled();
	});

	it("shows what became of one decided elsewhere meanwhile, not an error", async () => {
		post.mockImplementation(async () => {
			stored = () => request({ state: "declined", decided_at: "2026-12-15T11:00:00Z" });
			throw new ApiError(409, "This request has already been decided", "ASSISTANT_REQUEST_DECIDED");
		});
		open();
		fireEvent.click(await approve());

		expect(await screen.findByText(/^Declined .* Nothing was written\.$/)).toBeTruthy();
		expect(screen.queryByRole("alert")).toBeNull();
		noButtons();
	});

	it("says which days were marked when only some were", async () => {
		stored = () => approved({ ...daysOff, written: ["1", "2"] });
		open();

		expect(await screen.findByText(/only 2 of the 3 days/)).toHaveTextContent(
			"Mon Dec 21, Tue Dec 22.",
		);
	});

	it("never says written when the API can't say so", async () => {
		stored = () => approved({ written: [] });
		open();

		expect(await screen.findByText(/can't confirm that it was written/)).toBeTruthy();
		expect(screen.queryByText(/and it's written/)).toBeNull();
	});
});

describe("what is shown before it", () => {
	it("says when a session is there already at that time", async () => {
		const { session } = request();
		stored = () =>
			request({
				session: {
					...session,
					overlaps: [
						{
							id: "s9",
							project_id: "b",
							start: "2026-12-14T13:00:00Z",
							end: "2026-12-14T14:00:00Z",
						},
					],
				},
			});
		open();

		expect(await screen.findByRole("region", { name: "Sessions at that time" })).toHaveTextContent(
			/You already have a session at that time.*Beta/,
		);
	});

	it("gives each target as it is and as it would be", async () => {
		stored = () =>
			request({
				kind: "plan.set",
				session: null,
				plan: {
					week_of: "2026-12-14",
					targets: [
						{ project_id: "a", hours: 15, hours_now: 10 },
						{ project_id: "b", hours: 2.5, hours_now: null },
					],
				},
			});
		open();

		await approve();
		expect(screen.getByRole("row", { name: "Acme 10 h 15 h" })).toBeTruthy();
		expect(screen.getByRole("row", { name: "Beta none 2.5 h" })).toBeTruthy();
	});

	it("does not offer to approve a change it can't show", async () => {
		stored = () => request({ kind: "project.unheard_of", session: null });
		open();

		expect(await screen.findByRole("button", { name: "Decline" })).toBeTruthy();
		expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
	});
});

describe("nothing to decide", () => {
	it("says one that waited too long has expired", async () => {
		stored = () => request({ state: "expired" });
		open();

		expect(await screen.findByText(/^This expired .* nothing was written/)).toBeTruthy();
		noButtons();
	});

	it("says so when there is none for this account", async () => {
		stored = () => {
			throw new ApiError(404, "Request not found", "ASSISTANT_REQUEST_NOT_FOUND");
		};
		open();

		expect(await screen.findByRole("heading", { name: "This request isn't here" })).toBeTruthy();
		noButtons();
	});
});
