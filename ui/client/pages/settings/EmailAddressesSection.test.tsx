/**
 * An address is confirmed by a code that works only with the ticket this tab holds and
 * is spent by its first right answer. So what is pinned is that a reload keeps the
 * ticket, that an answer lost on the way is no dead end, and that the notice of a new
 * address doesn't warn of one's own.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, post };
});
const { toastSuccess } = vi.hoisted(() => ({ toastSuccess: vi.fn() }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: toastSuccess } }));

import type { AddressInfo, WayIn } from "@/features/auth";
import { ApiError } from "@/shared/api";
import { provideSession } from "@/shared/session";
import { NewAccessNotice } from "@/widgets/new-access";
import { EmailAddressesSection } from "./EmailAddressesSection";

const address = (name: string, fields: Partial<AddressInfo> = {}): AddressInfo => ({
	address: name,
	main: false,
	proved_at: "2026-12-01T10:00:00Z",
	signs_in_since: null,
	...fields,
});
const HOME = address("ana@home.test", { main: true });
const WORK = address("ana@work.test", { proved_at: "2026-12-02T10:00:00Z" });

const SINCE = "2026-12-03T10:00:00Z";
/** The way in that `one` is once it signs in, as the API reads it. */
const opening = (one: AddressInfo, fields: Partial<WayIn> = {}): WayIn => ({
	kind: "address",
	id: one.address.toLowerCase(),
	name: one.address.toLowerCase(),
	provider_name: null,
	added_at: one.signs_in_since ?? "",
	signs_in: true,
	confirms: true,
	only: false,
	goes_now_with: [],
	goes_at: null,
	...fields,
});

let me: { sends_mail?: boolean; addresses?: AddressInfo[]; ways_in?: WayIn[] };
/** Whether the deployment signs people in by email. */
let door: boolean;

const signInAs = (account: string) =>
	provideSession({
		getToken: () => `h.${btoa(JSON.stringify({ sub: account }))}.s`,
		getUserKey: () => null,
		subscribe: () => () => {},
		clear: () => {},
		signOut: async () => {},
	});

function open() {
	cleanup();
	render(
		<MemoryRouter>
			<QueryClientProvider
				client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
			>
				<EmailAddressesSection />
				<NewAccessNotice />
			</QueryClientProvider>
		</MemoryRouter>,
	);
}

const button = (name: string | RegExp) => screen.findByRole("button", { name });
const press = async (name: string | RegExp) => fireEvent.click(await button(name));
const type = (label: string, value: string) =>
	fireEvent.change(screen.getByLabelText(label), { target: { value } });

async function askFor(name: string) {
	await press("Add an address");
	type("Email address to add", name);
	await press("Send a code");
	await screen.findByLabelText("Code");
}
async function typeCode() {
	type("Code", "1234 5678");
	await press("Confirm");
}

beforeEach(() => {
	me = { sends_mail: true, addresses: [HOME] };
	get.mockImplementation(async (path: string) =>
		path === "/api/account/me" ? { identities: [], ways_in: [], ...me } : [],
	);
	door = false;
	vi.stubGlobal(
		"fetch",
		vi.fn(async () => new Response(JSON.stringify({ offered: door }))),
	);
	post.mockReset();
	post.mockImplementation(async (path: string) => {
		if (path.endsWith("/code")) return { ticket: "t1", resend_in_seconds: 60 };
		me = { ...me, addresses: [HOME, WORK] };
		return { address: WORK.address, proved_at: WORK.proved_at };
	});
	// A browser that has been told what there was.
	localStorage.setItem("beats:addresses-told:v1:ann", JSON.stringify([HOME.proved_at]));
	signInAs("ann");
});
afterEach(() => {
	cleanup();
	localStorage.clear();
	sessionStorage.clear();
	toastSuccess.mockReset();
	vi.unstubAllGlobals();
});

it("adds one with its code, also after a reload, and it is no news here", async () => {
	open();
	await askFor("Ana@Work.test");

	open();
	await screen.findByLabelText("Code");
	await typeCode();

	expect(await screen.findByText("ana@work.test")).toBeVisible();
	expect(post).toHaveBeenLastCalledWith("/api/account/addresses/prove", {
		ticket: "t1",
		code: "1234 5678",
	});
	expect(screen.queryByLabelText("Code")).toBeNull();
	expect(screen.queryByRole("region", { name: /new email address/i })).toBeNull();
});

it("keeps a code asked for by one account from another in the same tab", async () => {
	open();
	await askFor("ana@work.test");
	signInAs("bob");
	open();
	await button("Add an address");
	expect(screen.queryByLabelText("Code")).toBeNull();
});

it("finds the address there when the answer to its code was lost", async () => {
	open();
	await askFor("ana@work.test");
	post.mockImplementation(async () => {
		me = { ...me, addresses: [HOME, WORK] };
		throw new TypeError("Failed to fetch");
	});
	await typeCode();
	await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith("ana@work.test is confirmed"));
	expect(screen.queryByLabelText("Code")).toBeNull();
});

it("leaves the box open for a wrong code, with what the API says", async () => {
	open();
	await askFor("ana@work.test");
	post.mockRejectedValue(new ApiError(400, "That isn't the code.", "CODE_WRONG"));
	await typeCode();
	expect(await screen.findByRole("alert")).toHaveTextContent("That isn't the code.");
	expect(screen.getByLabelText("Code")).toBeVisible();
});

it("offers to confirm the main one, and never to remove it", async () => {
	me.addresses = [{ ...HOME, proved_at: null }, WORK];
	open();
	expect(await screen.findByText("Not confirmed")).toBeVisible();
	expect(screen.getByRole("button", { name: "Remove ana@work.test" })).toBeVisible();
	expect(screen.queryByRole("button", { name: "Remove ana@home.test" })).toBeNull();
	await press("Confirm");
	await screen.findByLabelText("Code");
	expect(post).toHaveBeenCalledWith("/api/account/addresses/code", { address: "ana@home.test" });
});

it("asks before it changes a main one that would be gone", async () => {
	me.addresses = [{ ...HOME, proved_at: null }, WORK];
	open();
	await press(/^Make it the main one/);
	expect(screen.getByRole("dialog")).toHaveTextContent("ana@home.test was never confirmed");
	expect(post).not.toHaveBeenCalled();
	fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Change it" }));
	await waitFor(() =>
		expect(post).toHaveBeenCalledWith("/api/account/addresses/main", { address: "ana@work.test" }),
	);
});

it("asks before it removes one", async () => {
	me.addresses = [HOME, WORK];
	open();
	await press("Remove ana@work.test");
	expect(post).not.toHaveBeenCalled();
	fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Remove" }));
	await waitFor(() =>
		expect(post).toHaveBeenCalledWith("/api/account/addresses/remove", {
			address: "ana@work.test",
		}),
	);
});

it("lets one sign in once its code was typed, and that is no news here", async () => {
	door = true;
	me.addresses = [HOME, WORK];
	localStorage.setItem(
		"beats:addresses-told:v1:ann",
		JSON.stringify([HOME.proved_at, WORK.proved_at]),
	);
	open();
	await press("Let it sign me in: ana@work.test");
	expect(screen.getByRole("dialog")).toHaveTextContent("anyone who can read its mail");
	expect(post).not.toHaveBeenCalled();
	await press("Send the code");
	await screen.findByLabelText("Code");
	expect(post).toHaveBeenCalledWith("/api/account/addresses/code", {
		address: "ana@work.test",
		to_sign_in: true,
	});

	post.mockImplementation(async () => {
		const work = { ...WORK, signs_in_since: SINCE };
		me = { ...me, addresses: [HOME, work], ways_in: [opening(work)] };
		return work;
	});
	// The mail is read, and the page opened anew.
	open();
	await screen.findByLabelText("Code");
	await typeCode();
	expect(await screen.findByText("Signs you in")).toBeVisible();
	expect(post).toHaveBeenLastCalledWith("/api/account/addresses/sign-in", {
		ticket: "t1",
		code: "1234 5678",
	});
	expect(screen.queryByRole("region", { name: /new email address/i })).toBeNull();
});

it("offers that of none where nobody is signed in by email", async () => {
	open();
	expect(await screen.findByText(/None of them signs anybody in/)).toBeVisible();
	expect(screen.queryByRole("button", { name: /Let it sign me in/ })).toBeNull();
});

it("has one that signs in stopped before it is removed, also the main one as it was typed", async () => {
	const home = { ...HOME, address: "Ana@Home.test", signs_in_since: SINCE };
	const work = { ...WORK, signs_in_since: "2026-12-04T10:00:00Z" };
	me = { ...me, addresses: [home, work], ways_in: [opening(home), opening(work)] };
	open();
	expect(await screen.findAllByText("Signs you in")).toHaveLength(2);
	expect(screen.queryByRole("button", { name: /^Remove/ })).toBeNull();
	await press("Stop signing in with it: Ana@Home.test");
	expect(await screen.findByRole("dialog")).toHaveAccessibleName(
		"Stop signing in with ana@home.test?",
	);
});

it("says that one signs nobody in while that is turned off, and begins no seven days", async () => {
	const work = { ...WORK, signs_in_since: SINCE };
	me = { ...me, addresses: [HOME, work], ways_in: [opening(work, { signs_in: false })] };
	open();
	expect(await screen.findByText("Doesn't sign you in here for now")).toBeVisible();
	expect(screen.getByText(/None of them signs anybody in/)).toBeVisible();
	await press("Stop signing in with it: ana@work.test");
	expect(await screen.findByRole("dialog")).toHaveTextContent("so it can't be stopped while");
});

it("says which is the only way in, and has no button for it", async () => {
	const home = { ...HOME, signs_in_since: SINCE };
	me = { ...me, addresses: [home], ways_in: [opening(home, { only: true })] };
	open();
	expect(await screen.findByText("Your only way in")).toBeVisible();
	expect(screen.queryByRole("button", { name: /^Stop/ })).toBeNull();
});

it.each([
	["an API from before addresses", {}],
	[
		"a deployment that sends no mail",
		{ sends_mail: false, addresses: [address("a@b.test", { main: true, proved_at: null })] },
	],
])("is not there with %s", async (_, answer) => {
	me = answer;
	open();
	await waitFor(() => expect(get).toHaveBeenCalledWith("/api/account/me", undefined));
	await new Promise((resolve) => setTimeout(resolve, 10));
	expect(screen.queryByText("Email addresses")).toBeNull();
	expect(screen.queryByText("Confirm your email address")).toBeNull();
});
