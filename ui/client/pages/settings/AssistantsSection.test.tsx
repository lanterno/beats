/**
 * What an assistant may read and change is the API's to hold, and the two ship
 * apart: an older API ignores what it does not know, and makes a token that
 * reads everything where some projects were asked for, or one that only reads
 * where the timer was. Such a token is revoked at once and never shown.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { get, post, del, toastError } = vi.hoisted(() => ({
	get: vi.fn(),
	post: vi.fn(),
	del: vi.fn(),
	toastError: vi.fn(),
}));
vi.mock("sonner", () => ({ toast: { error: toastError, success: vi.fn() } }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, post, del };
});

import { ApiError } from "@/shared/api";
import { AssistantsSection } from "./AssistantsSection";

const TOKENS = "/api/account/mcp-tokens";
const CHANGES = "/api/account/assistant-changes";
const SECRET = "lpm_secret";

const project = (id: string, name: string, archived = false) => ({ id, name, archived });

/** A token as the API lists it; `project_ids` is left out where an older API would. */
const token = (over: object = {}) => ({
	id: "t1",
	name: "Claude Code",
	created_at: "2026-12-15T10:00:00Z",
	last_used_on: null,
	expires_at: "2027-03-15T10:00:00Z",
	expires_on: "2027-03-15",
	...over,
});

let listed: object[];
let archivedAnswers: boolean;
let changes: () => object[];

beforeEach(() => {
	vi.clearAllMocks();
	listed = [];
	archivedAnswers = true;
	changes = () => [];
	get.mockImplementation(async (path: string) => {
		if (path === TOKENS) return listed;
		if (path === CHANGES) return changes();
		if (!path.includes("archived=true")) return [project("a", "Acme"), project("b", "Beta")];
		if (!archivedAnswers) throw new Error("no answer");
		return [project("old", "Old site", true)];
	});
	del.mockResolvedValue(undefined);
});
afterEach(cleanup);

function renderSection() {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	render(
		<MemoryRouter>
			<QueryClientProvider client={client}>
				<AssistantsSection />
			</QueryClientProvider>
		</MemoryRouter>,
	);
	fireEvent.change(screen.getByLabelText("Assistant name"), { target: { value: "Claude Code" } });
}

const newToken = () => screen.getByRole("button", { name: "New token" });
const timerToo = () => screen.getByRole("button", { name: "Also start and stop my timer" });

async function askForAcmeOnly() {
	renderSection();
	fireEvent.click(screen.getByRole("button", { name: "Only some" }));
	fireEvent.click(await screen.findByRole("checkbox", { name: "Acme" }));
	fireEvent.click(newToken());
}

describe("making a token", () => {
	it("asks for every project by sending no list", async () => {
		post.mockResolvedValue(token({ token: SECRET, project_ids: null }));
		renderSection();
		fireEvent.click(newToken());

		expect(await screen.findByText(SECRET)).toBeTruthy();
		expect(post).toHaveBeenCalledWith(TOKENS, { name: "Claude Code", lifetime_days: 90 });
		expect(del).not.toHaveBeenCalled();
	});

	it("sends the projects picked, and shows the token the API limited to them", async () => {
		post.mockResolvedValue(token({ token: SECRET, project_ids: ["a"] }));
		await askForAcmeOnly();

		expect(await screen.findByText(SECRET)).toBeTruthy();
		expect(post).toHaveBeenCalledWith(TOKENS, {
			name: "Claude Code",
			lifetime_days: 90,
			project_ids: ["a"],
		});
		expect(screen.getByText("Reads Acme")).toBeTruthy();
		expect(del).not.toHaveBeenCalled();
	});

	it("asks for the timer, and gives an example of when to run it", async () => {
		post.mockResolvedValue(
			token({ token: SECRET, project_ids: null, scopes: ["read", "write:timer"] }),
		);
		renderSection();
		fireEvent.click(timerToo());
		fireEvent.click(newToken());

		expect(await screen.findByText(SECRET)).toBeTruthy();
		expect(post).toHaveBeenCalledWith(TOKENS, {
			name: "Claude Code",
			lifetime_days: 90,
			scopes: ["read", "write:timer"],
		});
		expect(screen.getByText("Reads every project · can start and stop your timer")).toBeTruthy();
		expect(screen.getByText(/^When I say I am starting work/)).toBeTruthy();
		expect(del).not.toHaveBeenCalled();
	});

	it.each([
		["leaves the scopes out", {}],
		["answers one that only reads", { scopes: ["read"] }],
	])("revokes a token meant for the timer when the API %s", async (_, answer) => {
		post.mockResolvedValue(token({ token: SECRET, project_ids: null, ...answer }));
		renderSection();
		fireEvent.click(timerToo());
		fireEvent.click(newToken());

		await waitFor(() =>
			expect(toastError).toHaveBeenCalledWith(
				expect.stringContaining("start and stop your timer isn't available yet"),
			),
		);
		expect(del).toHaveBeenCalledWith(`${TOKENS}/t1`);
		expect(document.body.innerHTML).not.toContain(SECRET);
		expect(timerToo()).toHaveAttribute("aria-pressed", "true");
	});

	it("makes none while the choice is some projects and none is picked", async () => {
		renderSection();
		fireEvent.click(screen.getByRole("button", { name: "Only some" }));
		await screen.findByRole("checkbox", { name: "Acme" });

		expect(newToken()).toBeDisabled();
		fireEvent.keyDown(screen.getByLabelText("Assistant name"), { key: "Enter" });
		expect(post).not.toHaveBeenCalled();
	});

	it.each([
		["leaves the list out", {}],
		["answers every project", { project_ids: null }],
		["answers other projects", { project_ids: ["a", "b"] }],
	])("revokes the token and never shows it when the API %s", async (_, answer) => {
		post.mockResolvedValue(token({ token: SECRET, ...answer }));
		await askForAcmeOnly();

		await waitFor(() =>
			expect(toastError).toHaveBeenCalledWith(expect.stringContaining("isn't available yet")),
		);
		expect(del).toHaveBeenCalledWith(`${TOKENS}/t1`);
		expect(document.body.innerHTML).not.toContain(SECRET);
		// The form is as it was, to try again or to choose every project.
		expect(screen.getByRole("checkbox", { name: "Acme" })).toBeChecked();
	});

	it("says so, and lists the token, when it could not be revoked", async () => {
		post.mockImplementation(async () => {
			listed = [token()];
			return token({ token: SECRET });
		});
		del.mockRejectedValue(new Error("Failed to fetch"));
		await askForAcmeOnly();

		expect(
			await screen.findByRole("button", { name: "Revoke the token for Claude Code" }),
		).toBeTruthy();
		expect(toastError).toHaveBeenCalledWith(expect.stringContaining("couldn't be revoked"));
		expect(document.body.innerHTML).not.toContain(SECRET);
	});
});

describe("the token list", () => {
	it("names an archived project, and says which are gone", async () => {
		listed = [token({ project_ids: ["old", "deleted"] })];
		renderSection();

		expect(await screen.findByText("Reads Old site and one project that is gone")).toBeTruthy();
	});

	it("calls nothing gone while the archived projects can't be read", async () => {
		listed = [token({ project_ids: ["a", "old"] })];
		archivedAnswers = false;
		renderSection();

		expect(await screen.findByText("Reads Acme and 1 more")).toBeTruthy();
	});
});

describe("recent changes", () => {
	const change = (id: string, over: object = {}) => ({
		id,
		token_id: "t1",
		assistant: "Claude Code",
		action: "timer.start",
		project_id: "a",
		beat_id: "s1",
		from_project_id: null,
		from_beat_id: null,
		at: "2026-12-01T12:00:00Z",
		...over,
	});
	const rows = () => screen.getAllByRole("listitem").map((li) => li.textContent);

	it("shows nothing, and no error, on an API older than the record", async () => {
		changes = () => {
			throw new ApiError(404, "Not Found");
		};
		listed = [token()];
		renderSection();

		await screen.findByText("Reads every project");
		expect(get).toHaveBeenCalledWith(CHANGES);
		expect(screen.queryByText("Recent changes")).toBeNull();
		expect(toastError).not.toHaveBeenCalled();
	});

	it("names archived and gone projects, and keeps the older changes behind a button", async () => {
		changes = () => [
			change("5", { action: "timer.switch", project_id: "b", from_project_id: "a" }),
			change("4", { action: "timer.stop", project_id: "old" }),
			change("3", { project_id: "deleted" }),
			change("2", { assistant: "Revoked since" }),
		];
		renderSection();

		await screen.findByText(/started a project that is gone/);
		expect(rows()).toEqual([
			expect.stringContaining("Claude Code switched from Acme to Beta, "),
			expect.stringContaining("Claude Code stopped Old site, "),
			expect.stringContaining("Claude Code started a project that is gone, "),
		]);

		fireEvent.click(screen.getByRole("button", { name: "Show more" }));
		expect(rows()).toHaveLength(4);
		expect(screen.getByText("Revoked since")).toBeTruthy();
	});

	it("calls no project gone while the archived ones can't be read", async () => {
		archivedAnswers = false;
		changes = () => [change("1", { project_id: "old" })];
		renderSection();

		await screen.findByText("Recent changes");
		await waitFor(() => expect(rows()[0]).toContain("started a project, "));
	});
});
