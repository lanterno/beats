/**
 * An account that signs in through single sign-on has no passkeys. The section once
 * read "no passkeys" as "still loading" and said Loading... forever.
 *
 * Removing a passkey once took one click on the row's button, with no question asked.
 * It cannot be undone, and report links survive it, so it asks first, and another way
 * in signs for it.
 *
 * Adding one was impossible until #376: the only registration call was the sign-up,
 * which 409s for an email that already has a passkey. So the section's Remove button
 * never appeared on an ordinary account, and losing the one passkey locked it out.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const {
	listCredentials,
	actOnWayIn,
	startSsoConfirm,
	addPasskey,
	reauthenticate,
	reauthenticateWithCode,
	get,
} = vi.hoisted(() => ({
	listCredentials: vi.fn(),
	actOnWayIn: vi.fn(),
	startSsoConfirm: vi.fn(),
	addPasskey: vi.fn(),
	reauthenticate: vi.fn(),
	reauthenticateWithCode: vi.fn(),
	get: vi.fn(),
}));

vi.mock("@/features/auth/api/authApi", async () => {
	const actual = await vi.importActual<typeof import("@/features/auth/api/authApi")>(
		"@/features/auth/api/authApi",
	);
	return {
		...actual,
		listCredentials,
		actOnWayIn,
		startSsoConfirm,
		addPasskey,
		reauthenticate,
		reauthenticateWithCode,
	};
});
const { toastError, toastSuccess } = vi.hoisted(() => ({
	toastError: vi.fn(),
	toastSuccess: vi.fn(),
}));
vi.mock("sonner", () => ({ toast: { error: toastError, success: toastSuccess } }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get };
});

import type { WayIn } from "@/features/auth";
import { ApiError } from "@/shared/api";
import { takeReturnTo } from "@/shared/lib";
import { provideSession } from "@/shared/session";
import { NewAccessNotice } from "@/widgets/new-access";
import { PasskeysSection } from "./PasskeysSection";

const signedInAs = (account: string) => ({
	getToken: () => `h.${btoa(JSON.stringify({ sub: account }))}.s`,
	getUserKey: () => null,
	subscribe: () => () => {},
	clear: () => {},
	signOut: async () => {},
});

const reauthRequired = () =>
	new ApiError(403, "Sign in again to add a passkey.", "REAUTH_REQUIRED");

let queryClient: QueryClient;
/** The account's passkeys and its linked identities, as `/me` answers them. */
let ways: WayIn[];
let appOnSince: string | null;

function wrapper({ children }: { children: ReactNode }) {
	return (
		<MemoryRouter>
			<QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
		</MemoryRouter>
	);
}

const passkey = (id: string, name: string | null, added_at: string): WayIn => ({
	kind: "passkey",
	id,
	name,
	provider_name: null,
	added_at,
	signs_in: true,
	confirms: true,
	only: false,
	goes_now_with: [],
	goes_at: null,
});
const MAC = passkey("c1", "Mac", "2026-01-02T12:00:00Z");
const IPHONE = passkey("c2", "iPhone", "2026-03-04T12:00:00Z");
const KEY = passkey("c3", null, "2026-05-06T12:00:00Z");
const GOOGLE: WayIn = {
	...passkey("google", "ann@gmail.com", "2026-02-01T12:00:00Z"),
	kind: "provider",
	provider_name: "Google",
};
const credential = (way: WayIn) => ({
	id: way.id,
	device_name: way.name,
	created_at: way.added_at,
});
/** Answers `/me`, with no client to have report links. */
const me = async (path: string) =>
	path === "/api/account/me"
		? {
				identities: [],
				ways_in: ways,
				second_factor: {
					offered: true,
					on_since: appOnSince,
					goes_at: null,
					goes_now_with: [],
					recovery_codes_left: 10,
				},
			}
		: [];

function apiClient(id: string, archived: boolean) {
	return {
		id,
		name: id,
		contact_name: null,
		contact_email: null,
		currency: "EUR",
		minor_units: 2,
		rates: [],
		archived,
		created_at: "2026-01-01T00:00:00Z",
		currency_locked: false,
	};
}

function apiLink(id: string, clientId: string) {
	return {
		id,
		client_id: clientId,
		token: `token-${id}`,
		first: "2026-10-01",
		last: "2026-10-31",
		tz: "Europe/Berlin",
		show_amounts: true,
		show_entries: false,
		created_at: "2026-10-30T00:00:00Z",
	};
}

const LINKS: Record<string, unknown> = {
	"/api/clients/studio/links": [apiLink("l1", "studio"), apiLink("l2", "studio")],
	"/api/clients/bakery/links": [apiLink("l3", "bakery")],
};

/** One active client with two links and one archived client with one. */
function withReportLinks(links: (path: string) => unknown = (path) => LINKS[path]) {
	get.mockImplementation(async (path: string) => {
		if (path === "/api/clients/?archived=false") return [apiClient("studio", false)];
		if (path === "/api/clients/?archived=true") return [apiClient("bakery", true)];
		return path === "/api/account/me" ? me(path) : links(path);
	});
}

async function openRemoval(name: string) {
	render(<PasskeysSection />, { wrapper });
	await screen.findByText(name);
	// Remove only once the client lists are in, as they are in the app (the sidebar reads them).
	await waitFor(() => expect(queryClient.isFetching()).toBe(0));
	const row = screen.getByText(name).closest("li") as HTMLElement;
	fireEvent.click(within(row).getByTitle("Remove passkey"));
	return screen.findByRole("dialog");
}

beforeEach(() => {
	vi.clearAllMocks();
	queryClient = new QueryClient({
		defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
	});
	ways = [];
	appOnSince = null;
	get.mockImplementation(me);
	listCredentials.mockImplementation(async () =>
		ways.filter((way) => way.kind === "passkey").map(credential),
	);
	actOnWayIn.mockImplementation(async (act: { id: string }) => {
		ways = ways.filter((way) => way.id !== act.id);
		return { act, goes_at: null };
	});
	addPasskey.mockResolvedValue("c9");
	localStorage.clear();
	provideSession(signedInAs("ann"));
});

afterEach(cleanup);

describe("PasskeysSection", () => {
	it("says Loading... until the list answers", () => {
		get.mockReturnValue(new Promise(() => {}));

		render(<PasskeysSection />, { wrapper });

		expect(screen.getByText("Loading...")).toBeTruthy();
	});

	it("says an account with no passkeys has none", async () => {
		ways = [];

		render(<PasskeysSection />, { wrapper });

		expect(await screen.findByText(/No passkeys on this account/)).toBeTruthy();
		expect(screen.queryByText("Loading...")).toBeNull();
	});

	it("lists the passkeys an account has", async () => {
		ways = [MAC];

		render(<PasskeysSection />, { wrapper });

		expect(await screen.findByText("Mac")).toBeTruthy();
		expect(screen.queryByText("Loading...")).toBeNull();
	});

	it("asks before removing a passkey, and Cancel removes nothing", async () => {
		ways = [MAC, IPHONE, KEY];

		const dialog = await openRemoval("Mac");

		expect(dialog).toHaveAccessibleName("Remove the Mac passkey?");
		expect(dialog).toHaveTextContent("it stops signing you in on every device that holds it");
		expect(actOnWayIn).not.toHaveBeenCalled();

		fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

		await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
		expect(actOnWayIn).not.toHaveBeenCalled();
	});

	it("removes the passkey once another has signed for it", async () => {
		ways = [MAC, IPHONE, KEY];

		await openRemoval("iPhone");
		fireEvent.click(screen.getByRole("button", { name: "Remove with my passkey" }));

		await waitFor(() => expect(screen.queryByText("iPhone")).toBeNull());
		expect(actOnWayIn).toHaveBeenCalledWith({ act: "remove", kind: "passkey", id: "c2" });
		expect(screen.getByText("Mac")).toBeTruthy();
	});

	it.each([
		["nothing", [], "been there longer, so it goes in seven days"],
		["the older one", [MAC], "Confirm with the Mac passkey and it goes at once. With any other"],
		// Two that are both long there count as equally old, itself among them.
		["itself too", [MAC, IPHONE], "the Mac passkey or this one itself and it goes at once"],
		["anything", [MAC, IPHONE, KEY], "It goes at once, whichever you confirm with"],
	])("says beforehand when it would go, where %s removes it at once", async (_, by, said) => {
		ways = [MAC, { ...IPHONE, goes_now_with: by }, KEY];
		expect(await openRemoval("iPhone")).toHaveTextContent(said);
	});

	it("gives the focus back to the button when the question is put away", async () => {
		ways = [MAC, IPHONE];
		render(<PasskeysSection />, { wrapper });
		const row = (await screen.findByText("iPhone")).closest("li") as HTMLElement;
		const button = within(row).getByTitle("Remove passkey");
		button.focus();
		fireEvent.click(button);
		fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
		await waitFor(() => expect(button).toHaveFocus());
	});

	it("shows one that waits with its day, and keeps it when asked", async () => {
		const going = { ...MAC, goes_at: "2026-12-23T12:00:00Z" };
		ways = [going, IPHONE];
		actOnWayIn.mockImplementation(async (act) => {
			ways = [MAC, IPHONE];
			return { act, goes_at: null };
		});
		render(<PasskeysSection />, { wrapper });
		const row = (await screen.findByText("Mac")).closest("li") as HTMLElement;
		expect(row).toHaveTextContent("Goes on Dec 23, 2026");
		// It goes no sooner for being asked again.
		expect(within(row).queryByTitle("Remove passkey")).toBeNull();

		fireEvent.click(within(row).getByRole("button", { name: "Keep it" }));
		fireEvent.click(await screen.findByRole("button", { name: "Keep it with my passkey" }));
		await waitFor(() => expect(row).not.toHaveTextContent("Goes on"));
		expect(actOnWayIn).toHaveBeenCalledWith({ act: "keep", kind: "passkey", id: "c1" });
	});

	it("leaves for the provider where that is what they confirm with", async () => {
		window.history.replaceState({}, "", "/settings?tab=security");
		ways = [GOOGLE, IPHONE];
		await openRemoval("iPhone");
		fireEvent.click(screen.getByRole("button", { name: "Remove with Google" }));

		await waitFor(() =>
			expect(startSsoConfirm).toHaveBeenCalledWith("google", {
				act: "remove",
				kind: "passkey",
				id: "c2",
			}),
		);
		expect(takeReturnTo()).toBe("/settings?tab=security");
		expect(actOnWayIn).not.toHaveBeenCalled();
	});

	it("takes it out of the notice of a new one with it", async () => {
		localStorage.setItem(
			"beats:passkeys-told:v1:ann",
			JSON.stringify([MAC.added_at, KEY.added_at]),
		);
		ways = [MAC, IPHONE, KEY];
		render(<NewAccessNotice />, { wrapper });
		const notice = () => screen.queryByRole("region", { name: /New passkey/ });
		await waitFor(() => expect(notice()).not.toBeNull());

		render(<PasskeysSection />, { wrapper });
		const row = (await screen.findByText("Mar 4, 2026")).closest("li") as HTMLElement;
		fireEvent.click(within(row).getByTitle("Remove passkey"));
		fireEvent.click(await screen.findByRole("button", { name: "Remove with my passkey" }));

		await waitFor(() => expect(notice()).toBeNull());
	});

	it("offers no removal of the account's only way in, and the only passkey's beside a linked one", async () => {
		ways = [{ ...MAC, only: true }];
		render(<PasskeysSection />, { wrapper });
		await screen.findByText("Mac");
		expect(screen.queryByTitle("Remove passkey")).toBeNull();
		cleanup();

		queryClient.clear();
		ways = [MAC, GOOGLE];
		expect(await openRemoval("Mac")).toHaveTextContent("sign in with what else is on your account");
		fireEvent.click(screen.getByRole("button", { name: "Remove with my passkey" }));
		expect(await screen.findByText(/No passkeys on this account/)).toBeTruthy();
	});

	it("names the passkey that will be the only one left", async () => {
		ways = [MAC, IPHONE];

		const dialog = await openRemoval("Mac");

		expect(dialog).toHaveTextContent("The iPhone passkey will be the only one left.");
	});

	it("says nothing of the last one while more than one will be left", async () => {
		ways = [MAC, IPHONE, KEY];

		const dialog = await openRemoval("Mac");

		expect(dialog).not.toHaveTextContent("only one left");
	});

	it("counts the report links still working, archived clients' too", async () => {
		ways = [MAC, IPHONE, KEY];
		withReportLinks();

		const dialog = await openRemoval("Mac");

		expect(dialog).toHaveTextContent("Your 3 report links keep working");
	});

	it("offers to add one, and re-reads the list once it is added", async () => {
		ways = [MAC];

		render(<PasskeysSection />, { wrapper });
		const add = await screen.findByRole("button", { name: /Add a passkey/ });
		ways = [MAC, IPHONE];
		fireEvent.click(add);

		await waitFor(() => expect(addPasskey).toHaveBeenCalledTimes(1));
		await screen.findByText("iPhone");
		expect(toastSuccess).toHaveBeenCalledWith("Passkey added");
	});

	it("remembers the one it adds as the person's own, and none the API refused", async () => {
		const told = () => JSON.parse(localStorage.getItem("beats:passkeys-told:v1:ann") ?? "null");
		localStorage.setItem("beats:passkeys-told:v1:ann", JSON.stringify([MAC.added_at]));
		ways = [MAC];
		addPasskey.mockRejectedValueOnce(new ApiError(400, "No.", "BAD_REQUEST"));
		render(<PasskeysSection />, { wrapper });
		const add = await screen.findByRole("button", { name: /Add a passkey/ });

		fireEvent.click(add);
		await waitFor(() => expect(toastError).toHaveBeenCalled());
		expect(told()).toEqual([MAC.added_at]);

		await waitFor(() => expect(add).toBeEnabled());
		const added = passkey("c9", "Mac", "2026-12-15T15:56:21.410903");
		ways = [MAC, added];
		fireEvent.click(add);
		await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith("Passkey added"));
		expect(told()).toEqual([MAC.added_at, added.added_at]);
	});

	it("asks an older session to confirm with a passkey, then adds the new one", async () => {
		// A passkey outlives the session that adds it, so the API wants a recent
		// sign-in first, as it does to make an assistant token.
		ways = [MAC];
		addPasskey.mockRejectedValueOnce(reauthRequired()).mockResolvedValueOnce("c9");
		reauthenticate.mockResolvedValue(undefined);

		render(<PasskeysSection />, { wrapper });
		fireEvent.click(await screen.findByRole("button", { name: /Add a passkey/ }));
		const dialog = await screen.findByRole("dialog");
		expect(dialog).toHaveAccessibleName("Confirm it's you");
		fireEvent.click(screen.getByRole("button", { name: "Use my passkey" }));

		await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith("Passkey added"));
		expect(reauthenticate).toHaveBeenCalledTimes(1);
		expect(addPasskey).toHaveBeenCalledTimes(2);
	});

	it("has an account with no passkey confirm through its provider", async () => {
		ways = [GOOGLE];
		addPasskey.mockRejectedValue(reauthRequired());

		render(<PasskeysSection />, { wrapper });
		fireEvent.click(await screen.findByRole("button", { name: /Add a passkey/ }));
		await screen.findByRole("dialog");
		expect(screen.queryByRole("button", { name: "Use my passkey" })).toBeNull();
		fireEvent.click(screen.getByRole("button", { name: "Use Google" }));

		await waitFor(() => expect(startSsoConfirm).toHaveBeenCalledWith("google", undefined));
		expect(reauthenticate).not.toHaveBeenCalled();
		expect(toastError).not.toHaveBeenCalled();
	});

	it("has it confirmed with a code where the authenticator app is on, not the provider", async () => {
		ways = [GOOGLE];
		appOnSince = "2026-05-01T12:00:00Z";
		addPasskey.mockRejectedValueOnce(reauthRequired()).mockResolvedValueOnce("c9");
		reauthenticateWithCode
			.mockRejectedValueOnce(new ApiError(400, "That isn't the code.", "CODE_WRONG"))
			.mockResolvedValueOnce(undefined);

		render(<PasskeysSection />, { wrapper });
		fireEvent.click(await screen.findByRole("button", { name: /Add a passkey/ }));
		await screen.findByRole("dialog");
		expect(screen.queryByRole("button", { name: "Use Google" })).toBeNull();
		const typeCode = (code: string) => {
			fireEvent.change(screen.getByLabelText("Code from your app"), { target: { value: code } });
			fireEvent.click(screen.getByRole("button", { name: "Use the code" }));
		};
		typeCode("000000");
		expect(await screen.findByRole("alert")).toHaveTextContent("That isn't the code.");
		expect(addPasskey).toHaveBeenCalledTimes(1);
		typeCode("123456");

		await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith("Passkey added"));
		expect(reauthenticateWithCode).toHaveBeenLastCalledWith("123456");
		expect(addPasskey).toHaveBeenCalledTimes(2);
	});

	it("takes no code for removing one: the app signs for itself alone", async () => {
		ways = [GOOGLE, IPHONE];
		appOnSince = "2026-05-01T12:00:00Z";
		await openRemoval("iPhone");
		expect(screen.getByRole("button", { name: "Remove with Google" })).toBeTruthy();
		expect(screen.queryByRole("button", { name: /code/ })).toBeNull();
	});

	it("urges a second one while there is only one", async () => {
		ways = [{ ...MAC, only: true }];

		render(<PasskeysSection />, { wrapper });

		expect(await screen.findByText(/losing this one doesn't lock you out/)).toBeTruthy();
	});

	it("says nothing of a second one once there are two", async () => {
		ways = [MAC, IPHONE];

		render(<PasskeysSection />, { wrapper });

		await screen.findByText("Mac");
		expect(screen.queryByText(/losing this one doesn't lock you out/)).toBeNull();
	});

	it("says a device that already has one already has one", async () => {
		ways = [MAC];
		const already = new Error("already registered");
		already.name = "InvalidStateError";
		addPasskey.mockRejectedValue(already);

		render(<PasskeysSection />, { wrapper });
		fireEvent.click(await screen.findByRole("button", { name: /Add a passkey/ }));

		await waitFor(() =>
			expect(toastError).toHaveBeenCalledWith(
				"This device already has a passkey for your account.",
			),
		);
	});

	it("still asks when the report links cannot be counted", async () => {
		ways = [MAC, IPHONE, KEY];
		withReportLinks(() => Promise.reject(new TypeError("Failed to fetch")));

		const dialog = await openRemoval("Mac");

		expect(dialog).toHaveAccessibleName("Remove the Mac passkey?");
		expect(dialog).not.toHaveTextContent("report link");
	});
});
