import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

vi.mock("@/entities/client", () => ({
	useCurrencies: () => ({ data: [{ code: "EUR", minorUnits: 2 }] }),
}));
const { success } = vi.hoisted(() => ({ success: vi.fn() }));
vi.mock("sonner", () => ({ toast: { success } }));

import { TimeImportSection } from "./TimeImportSection";
import type { TimeImportPreview } from "./timeImport";

const FOUND: TimeImportPreview = {
	people: [{ name: "Ada", entries: 3 }],
	person: "Ada",
	unclear_date: null,
	without_times: 0,
	sessions: 3,
	hours: 4.5,
	first_day: "2026-03-02",
	last_day: "2026-03-04",
	already: 0,
	left_out: 0,
	projects: [
		{
			key: "a",
			client: "Acme",
			name: "Website",
			sessions: 2,
			hours: 3,
			already: 0,
			existing: null,
		},
		{ key: "b", client: null, name: "Garden", sessions: 1, hours: 1.5, already: 0, existing: null },
	],
};
const UNREAD = { ...FOUND, sessions: 0, hours: 0, first_day: null, last_day: null, projects: [] };

const fetched = vi.fn();

function answer(body: unknown, status = 200) {
	fetched.mockResolvedValueOnce(new Response(JSON.stringify(body), { status }));
}

/** What the nth request said beside the file. */
function said(n: number, field: string) {
	const body = fetched.mock.calls[n][1].body as FormData;
	expect(body.get("file")).toBeInstanceOf(File);
	return JSON.parse(body.get(field) as string);
}

async function choose() {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<TimeImportSection />
		</QueryClientProvider>,
	);
	await userEvent.upload(
		screen.getByLabelText("CSV file of time entries"),
		new File(["Project,Date"], "hours.csv", { type: "text/csv" }),
	);
}

beforeEach(() => {
	fetched.mockReset();
	success.mockReset();
	vi.stubGlobal("fetch", fetched);
});
afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

it("imports nothing before it was shown, and then what was chosen", async () => {
	answer(FOUND);
	answer({ sessions: 2, already: 0, projects: 1, clients: 1 });
	await choose();
	await screen.findByText("3 sessions, 4.5 h");
	expect(fetched).toHaveBeenCalledTimes(1);

	// Work for a client is taken for freelance work, and the rest is not.
	expect(screen.getByLabelText(/^Website/)).toHaveValue("freelance");
	expect(screen.getByLabelText(/^Garden/)).toHaveValue("side_project");
	await userEvent.selectOptions(screen.getByLabelText(/^Garden/), "leave_out");
	await userEvent.selectOptions(screen.getByLabelText("Bill the freelance projects"), "EUR");
	await userEvent.click(screen.getByRole("button", { name: "Import 2 sessions" }));

	await waitFor(() =>
		expect(success).toHaveBeenCalledWith(
			"Brought 2 sessions along, with 1 new project and 1 new client",
		),
	);
	expect(said(1, "choices")).toEqual({
		person: null,
		day_first: null,
		projects: { a: "freelance", b: "leave_out" },
		currency: "EUR",
	});
});

it("doesn't send a currency no project is billed in any more", async () => {
	answer(FOUND);
	answer({ sessions: 3, already: 0, projects: 2, clients: 0 });
	await choose();
	await userEvent.selectOptions(await screen.findByLabelText("Bill the freelance projects"), "EUR");
	await userEvent.selectOptions(screen.getByLabelText(/^Website/), "side_project");
	await userEvent.click(screen.getByRole("button", { name: "Import 3 sessions" }));
	await waitFor(() => expect(success).toHaveBeenCalled());
	expect(said(1, "choices").currency).toBeNull();
});

it("asks whose rows, then how the dates are written, and keeps both answers", async () => {
	const people = [
		{ name: "Ada", entries: 3 },
		{ name: "Grace", entries: 2 },
	];
	answer({ ...UNREAD, people, person: null });
	answer({ ...UNREAD, people, person: "Grace", unclear_date: "03/04/2026" });
	answer({ ...FOUND, people, person: "Grace" });
	await choose();
	await userEvent.selectOptions(await screen.findByLabelText(/Which one are you/), "Grace");
	// Going through the names reads nothing yet.
	expect(fetched).toHaveBeenCalledTimes(1);
	await userEvent.click(screen.getByRole("button", { name: "Show my hours" }));
	await userEvent.click(await screen.findByRole("button", { name: "April 3, 2026" }));
	await screen.findByText("3 sessions, 4.5 h");
	expect(said(2, "reading")).toEqual({ person: "Grace", day_first: true });

	// The dates read the other way round leave the choices as they were.
	await userEvent.selectOptions(screen.getByLabelText(/^Garden/), "leave_out");
	answer({ ...FOUND, people, person: "Grace", hours: 4 });
	await userEvent.click(screen.getByRole("button", { name: "Month, then day" }));
	await screen.findByText("3 sessions, 4 h");
	expect(screen.getByLabelText(/^Garden/)).toHaveValue("leave_out");

	// Nor does another name bring in the rows of the one before.
	await userEvent.selectOptions(screen.getByLabelText(/Which one are you/), "Ada");
	expect(screen.queryByRole("button", { name: /^Import/ })).toBeNull();
});

it("says why a file can't be read, and that a try that broke off can be repeated", async () => {
	answer({ detail: "This file is empty.", code: "NOT_A_TIME_EXPORT" }, 422);
	await choose();
	expect(await screen.findByRole("alert")).toHaveTextContent("This file is empty.");

	answer(FOUND);
	await userEvent.upload(
		screen.getByLabelText("CSV file of time entries"),
		new File(["x"], "again.csv", { type: "text/csv" }),
	);
	fetched.mockRejectedValueOnce(new TypeError("Failed to fetch"));
	await userEvent.click(await screen.findByRole("button", { name: "Import 3 sessions" }));
	expect(await screen.findByRole("alert")).toHaveTextContent("nothing comes in twice");
	expect(screen.getByLabelText(/^Website/)).toHaveValue("freelance");
});

it("goes on where an earlier import went, and counts only what is new", async () => {
	const existing = { id: "p1", name: "Site", imported: true, unbilled: false };
	const [website, garden] = FOUND.projects;
	answer({ ...FOUND, already: 1, projects: [{ ...website, already: 1, existing }, garden] });
	await choose();
	const places = within(await screen.findByLabelText(/^Website/)).getAllByRole("option");
	expect(places.map((o) => o.textContent)).toEqual(["Your project Site", "Leave out"]);
	screen.getByRole("button", { name: "Import 2 sessions" });
	expect(screen.queryByLabelText("Bill the freelance projects")).toBeNull();
});

it("bills what came before without a currency, once one is chosen", async () => {
	const [website, garden] = FOUND.projects;
	const existing = { id: "p1", name: "Website", imported: true, unbilled: true };
	answer({
		...FOUND,
		already: 3,
		projects: [
			{ ...website, already: 2, existing },
			{ ...garden, already: 1, existing: { ...existing, id: "p2", unbilled: false } },
		],
	});
	answer({ sessions: 0, already: 3, projects: 0, clients: 1 });
	await choose();
	const bill = await screen.findByRole("button", { name: "Bill 1 project to its client" });
	expect(bill).toBeDisabled();
	// What needs no client is not asked about.
	expect(screen.queryByText("Garden")).toBeNull();
	await userEvent.selectOptions(screen.getByLabelText("Bill the freelance projects"), "EUR");
	await userEvent.click(bill);
	await waitFor(() =>
		expect(success).toHaveBeenCalledWith("Billed 1 project to its client, with 1 new client"),
	);
	expect(said(1, "choices")).toMatchObject({ projects: { a: "freelance" }, currency: "EUR" });
});

it("asks nothing of a file that is all here and billed", async () => {
	const [website] = FOUND.projects;
	const existing = { id: "p1", name: "Website", imported: true, unbilled: false };
	answer({
		...FOUND,
		sessions: 2,
		already: 2,
		projects: [{ ...website, already: 2, existing }],
	});
	await choose();
	await screen.findByText(/^Everything in this file is here already/);
	expect(screen.queryByRole("button", { name: /^(Bill|Import)/ })).toBeNull();
	expect(screen.queryByLabelText("Bill the freelance projects")).toBeNull();
});

it("bills what an import that broke off made and didn't get to", async () => {
	const existing = { id: "p1", name: "Website", imported: true, unbilled: true };
	const [website, garden] = FOUND.projects;
	answer({
		...FOUND,
		projects: [
			{ ...website, existing },
			{ ...garden, already: 1 },
		],
	});
	answer({ sessions: 2, already: 1, projects: 0, clients: 1 });
	await choose();
	await userEvent.selectOptions(await screen.findByLabelText("Bill the freelance projects"), "EUR");
	// All of this one's are here, so there is nothing to choose.
	expect(screen.queryByLabelText(/^Garden/)).toBeNull();
	await userEvent.click(screen.getByRole("button", { name: "Import 2 sessions" }));
	await waitFor(() => expect(success).toHaveBeenCalled());
	expect(said(1, "choices")).toMatchObject({ projects: { a: "freelance" }, currency: "EUR" });
});
