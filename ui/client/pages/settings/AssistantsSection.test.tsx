/**
 * The limit on what an assistant reads is the API's to hold, and the two ship
 * apart: an API older than the limit ignores `project_ids` and makes a token that
 * reads everything. Such a token is revoked at once and never shown.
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

import { AssistantsSection } from "./AssistantsSection";

const TOKENS = "/api/account/mcp-tokens";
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

beforeEach(() => {
	vi.clearAllMocks();
	listed = [];
	archivedAnswers = true;
	get.mockImplementation(async (path: string) => {
		if (path === TOKENS) return listed;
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
