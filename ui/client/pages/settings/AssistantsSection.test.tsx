/**
 * What an assistant may read and change is the API's to hold, and the two ship
 * apart: an older API ignores what it does not know, and makes a token that
 * reads everything where some projects were asked for, or one that only reads
 * where the timer was. Such a token is revoked at once and never shown. One
 * that knows the timer and not notes refuses to make it.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
import { provideSession } from "@/shared/session";
import { AssistantsSection } from "./AssistantsSection";

const TOKENS = "/api/account/mcp-tokens";
const CHANGES = "/api/account/assistant-changes";
const NOTES = "/api/assistant-notes?out_of_reach=true&limit=100";
const WAITING = "/api/assistant-requests";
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
let leftBehind: object[];
let waiting: () => object[];
/** The answer about signing in; as an API older than it gives, unless a test says otherwise. */
let signIn: Response;

beforeEach(() => {
	vi.clearAllMocks();
	signIn = new Response('{"detail":"Not authenticated"}', { status: 401 });
	vi.stubGlobal(
		"fetch",
		vi.fn(async () => signIn),
	);
	listed = [];
	archivedAnswers = true;
	changes = () => [];
	leftBehind = [];
	waiting = () => [];
	get.mockImplementation(async (path: string) => {
		if (path === TOKENS) return listed;
		if (path === CHANGES) return changes();
		if (path === WAITING) return waiting();
		if (path === NOTES) return { notes: leftBehind, next_before: null };
		if (!path.includes("archived=true")) return [project("a", "Acme"), project("b", "Beta")];
		if (!archivedAnswers) throw new Error("no answer");
		return [project("old", "Old site", true)];
	});
	del.mockResolvedValue(undefined);
});
afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

async function renderSection() {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	render(
		<MemoryRouter>
			<QueryClientProvider client={client}>
				<AssistantsSection />
			</QueryClientProvider>
		</MemoryRouter>,
	);
	fireEvent.change(await screen.findByLabelText("Assistant name"), {
		target: { value: "Claude Code" },
	});
}

const newToken = () => screen.getByRole("button", { name: "New token" });
const timerToo = () => screen.getByRole("button", { name: "Start and stop my timer" });
const hoursToo = () => screen.getByRole("button", { name: "Ask to change my hours" });
const notesToo = () => screen.getByRole("button", { name: "Leave notes" });

async function askForAcmeOnly() {
	await renderSection();
	fireEvent.click(screen.getByRole("button", { name: "Only some" }));
	fireEvent.click(await screen.findByRole("checkbox", { name: "Acme" }));
	fireEvent.click(newToken());
}

describe("making a token", () => {
	it("asks for every project by sending no list", async () => {
		post.mockResolvedValue(token({ token: SECRET, project_ids: null }));
		await renderSection();
		fireEvent.click(newToken());

		expect(await screen.findByText(SECRET)).toBeTruthy();
		expect(post).toHaveBeenCalledWith(TOKENS, { name: "Claude Code", lifetime_days: 90 });
		expect(del).not.toHaveBeenCalled();
	});

	it("remembers it as the person's own, so the app never says it as news", async () => {
		provideSession({
			getToken: () => `h.${btoa(JSON.stringify({ sub: "ann" }))}.s`,
			getUserKey: () => null,
			subscribe: () => () => {},
			clear: () => {},
			signOut: async () => {},
		});
		localStorage.setItem("beats:assistants-told:v1:ann", '["t0"]');
		post.mockResolvedValue(token({ token: SECRET, project_ids: null }));
		await renderSection();
		fireEvent.click(newToken());

		await screen.findByText(SECRET);
		expect(localStorage.getItem("beats:assistants-told:v1:ann")).toBe('["t0","t1"]');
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
		await renderSection();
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
		await renderSection();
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

	it("asks for notes alone, and gives an example of when to leave one", async () => {
		post.mockResolvedValue(
			token({ token: SECRET, project_ids: ["a"], scopes: ["read", "write:notes"] }),
		);
		await renderSection();
		expect(screen.getByText("With all three off, it only reads.")).toBeTruthy();
		fireEvent.click(notesToo());
		fireEvent.click(screen.getByRole("button", { name: "Only some" }));
		fireEvent.click(await screen.findByRole("checkbox", { name: "Acme" }));
		fireEvent.click(newToken());

		expect(await screen.findByText(SECRET)).toBeTruthy();
		expect(post).toHaveBeenCalledWith(TOKENS, {
			name: "Claude Code",
			lifetime_days: 90,
			project_ids: ["a"],
			scopes: ["read", "write:notes"],
		});
		expect(screen.getByText("Reads Acme · can leave notes there")).toBeTruthy();
		expect(screen.getByText(/^When we start, read the .* notes/)).toBeTruthy();
	});

	it("asks to let it ask for changes, and says nothing is written without a yes", async () => {
		post.mockResolvedValue(
			token({ token: SECRET, project_ids: null, scopes: ["read", "write:time"] }),
		);
		await renderSection();
		fireEvent.click(hoursToo());
		expect(screen.getByText(/Nothing is written until you approve it here/)).toBeTruthy();
		fireEvent.click(newToken());

		expect(await screen.findByText(SECRET)).toBeTruthy();
		expect(post).toHaveBeenCalledWith(TOKENS, {
			name: "Claude Code",
			lifetime_days: 90,
			scopes: ["read", "write:time"],
		});
		expect(screen.getByText("Reads every project · can ask to change your hours")).toBeTruthy();
		expect(screen.getByText(/give me the link to approve/)).toBeTruthy();
	});

	it("revokes a token that may do only one of the two asked for", async () => {
		post.mockResolvedValue(
			token({ token: SECRET, project_ids: null, scopes: ["read", "write:timer"] }),
		);
		await renderSection();
		fireEvent.click(timerToo());
		fireEvent.click(notesToo());
		fireEvent.click(newToken());

		await waitFor(() =>
			expect(toastError).toHaveBeenCalledWith(
				"Letting an assistant leave notes isn't available yet, so no token was made. Try again later.",
			),
		);
		expect(del).toHaveBeenCalledWith(`${TOKENS}/t1`);
		expect(document.body.innerHTML).not.toContain(SECRET);
	});

	it("says plainly that notes aren't there yet when the API refuses the scope", async () => {
		post.mockRejectedValue(
			new ApiError(422, "Validation failed for 1 field: scopes.2 (…)", "VALIDATION_ERROR", [
				{ path: "scopes.2", message: "Input should be 'read' or 'write:timer'", type: "literal" },
			]),
		);
		await renderSection();
		fireEvent.click(timerToo());
		fireEvent.click(notesToo());
		fireEvent.click(newToken());

		await waitFor(() =>
			expect(toastError).toHaveBeenCalledWith(
				"Letting an assistant leave notes isn't available yet, so no token was made. Try again later.",
			),
		);
		expect(del).not.toHaveBeenCalled();
	});

	it("makes none while the choice is some projects and none is picked", async () => {
		await renderSection();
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
			await screen.findByRole("button", { name: "Revoke access for Claude Code" }),
		).toBeTruthy();
		expect(toastError).toHaveBeenCalledWith(expect.stringContaining("couldn't be revoked"));
		expect(document.body.innerHTML).not.toContain(SECRET);
	});
});

describe("connecting by signing in", () => {
	const ADDRESS = "https://api.example.test/api/mcp";
	const form = () => screen.queryByRole("button", { name: "New token" });

	it("comes first where the API offers it, with the token folded behind it", async () => {
		signIn = Response.json({ resource: ADDRESS });
		await renderSection();

		expect(screen.getByText(ADDRESS)).toBeTruthy();
		expect(screen.getByText(`claude mcp add --transport http lifepete ${ADDRESS}`)).toBeTruthy();
		expect(form()).toBeNull();
		fireEvent.click(screen.getByRole("button", { name: /^Use a token/ }));
		expect(form()).toBeTruthy();
	});

	it("keeps a token just made when its way is folded, since it is shown once", async () => {
		signIn = Response.json({ resource: ADDRESS });
		post.mockResolvedValue({ ...token(), token: SECRET });
		await renderSection();
		const fold = screen.getByRole("button", { name: /^Use a token/ });
		fireEvent.click(fold);
		fireEvent.click(newToken());
		await screen.findByText(SECRET);

		fireEvent.click(fold);
		fireEvent.click(fold);
		expect(screen.getByText(SECRET)).toBeVisible();
	});

	it.each([
		["an API older than it", () => new Response("{}", { status: 401 })],
		["a server over plain http", () => new Response("{}", { status: 404 })],
		["a server that answers every path with the app", () => new Response("<!doctype html>")],
	])("is not offered by %s, and the token is", async (_, answer) => {
		signIn = answer();
		await renderSection();
		expect(form()).toBeTruthy();
		expect(screen.queryByRole("button", { name: /^Use a token/ })).toBeNull();
	});
});

describe("the list", () => {
	it("says how each is connected, and from where", async () => {
		listed = [
			token({ id: "s", connected_by: "sign_in", client_domain: "claude.ai" }),
			token({ id: "t", connected_by: "token", client_domain: null }),
			token({ id: "older" }),
		];
		await renderSection();

		const list = within(await screen.findByRole("list", { name: "Connected assistants" }));
		expect(list.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
			expect.stringContaining("Connected by signing in, from claude.ai · "),
			expect.stringContaining("Token · "),
			expect.stringContaining("Token · "),
		]);
	});

	it("says what a token may change, where it reads", async () => {
		listed = [token({ project_ids: ["a"], scopes: ["read", "write:timer", "write:notes"] })];
		await renderSection();

		expect(
			await screen.findByText(
				"Reads Acme · can start and stop your timer there · can leave notes there",
			),
		).toBeTruthy();
	});

	it("names an archived project, and says which are gone", async () => {
		listed = [token({ project_ids: ["old", "deleted"] })];
		await renderSection();

		expect(await screen.findByText("Reads Old site and one project that is gone")).toBeTruthy();
	});

	it("calls nothing gone while the archived projects can't be read", async () => {
		listed = [token({ project_ids: ["a", "old"] })];
		archivedAnswers = false;
		await renderSection();

		expect(await screen.findByText("Reads Acme and 1 more")).toBeTruthy();
	});
});

describe("waiting for you", () => {
	it("lists what an assistant asked for, each leading to its page", async () => {
		waiting = () => [
			{
				id: "r1",
				assistant: "Claude Code",
				kind: "day_off.mark",
				state: "pending",
				written: [],
				at: "2026-12-15T10:00:00Z",
				decided_at: null,
				expires_at: "2026-12-16T10:00:00Z",
				session: null,
				plan: null,
				days_off: {
					project_id: "a",
					start: "2026-12-21",
					end: "2026-12-22",
					days: ["2026-12-21", "2026-12-22"],
					type: "vacation",
					half_day: false,
				},
			},
		];
		await renderSection();

		const list = within(await screen.findByRole("region", { name: "Waiting for you" }));
		expect(list.getByRole("listitem")).toHaveTextContent(
			"Claude Code asks to mark 2 days off on Acme",
		);
		expect(list.getByRole("link", { name: "Review" })).toHaveAttribute(
			"href",
			"/assistant-requests/r1",
		);
	});

	it("is absent, with no error, on an API older than requests", async () => {
		waiting = () => {
			throw new ApiError(404, "Not Found");
		};
		listed = [token()];
		await renderSection();

		await screen.findByText("Reads every project");
		expect(get).toHaveBeenCalledWith(WAITING);
		expect(screen.queryByText("Waiting for you")).toBeNull();
		expect(toastError).not.toHaveBeenCalled();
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
		await renderSection();

		await screen.findByText("Reads every project");
		expect(get).toHaveBeenCalledWith(CHANGES);
		expect(screen.queryByText("Recent changes")).toBeNull();
		expect(toastError).not.toHaveBeenCalled();
	});

	it("names archived and gone projects, and keeps the older changes behind a button", async () => {
		changes = () => [
			change("5", { action: "timer.switch", project_id: "b", from_project_id: "a" }),
			change("4", { action: "timer.stop", project_id: "old", client_domain: "tool.example" }),
			change("3", { project_id: "deleted" }),
			change("2", { assistant: "Revoked since" }),
		];
		await renderSection();

		await screen.findByText(/started a project that is gone/);
		expect(rows()).toEqual([
			expect.stringContaining("Claude Code switched from Acme to Beta, "),
			expect.stringContaining("Claude Code from tool.example stopped Old site, "),
			expect.stringContaining("Claude Code started a project that is gone, "),
		]);

		fireEvent.click(screen.getByRole("button", { name: "Show more" }));
		expect(rows()).toHaveLength(4);
		expect(screen.getByText("Revoked since")).toBeTruthy();
	});

	it("calls no project gone while the archived ones can't be read", async () => {
		archivedAnswers = false;
		changes = () => [change("1", { project_id: "old" })];
		await renderSection();

		await screen.findByText("Recent changes");
		await waitFor(() => expect(rows()[0]).toContain("started a project, "));
	});
});

describe("notes on projects the person has left", () => {
	it("lists them to delete, since no other page shows them", async () => {
		leftBehind = [
			{
				id: "n1",
				assistant: "Codex",
				project_id: "gone",
				beat_id: "s1",
				summary: "Moved the crane",
				references: [],
				at: "2026-12-15T10:00:00Z",
			},
		];
		await renderSection();

		const region = await screen.findByRole("region", { name: "Notes on projects you've left" });
		expect(within(region).getByText("Moved the crane")).toBeTruthy();
		fireEvent.click(within(region).getByRole("button", { name: "Delete the note from Codex" }));
		fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
		await waitFor(() => expect(del).toHaveBeenCalledWith("/api/assistant-notes/n1"));
	});
});
