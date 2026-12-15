/**
 * An account that signs in through single sign-on has no passkeys. The section once
 * read "no passkeys" as "still loading" and said Loading... forever.
 *
 * Removing a passkey once took one click on the row's button, with no question asked.
 * It cannot be undone, and report links survive it, so it now asks first.
 *
 * Adding one was impossible until #376: the only registration call was the sign-up,
 * which 409s for an email that already has a passkey. So the section's Remove button
 * never appeared on an ordinary account, and losing the one passkey locked it out.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { listCredentials, deleteCredential, addPasskey, reauthenticate, get } = vi.hoisted(() => ({
	listCredentials: vi.fn(),
	deleteCredential: vi.fn(),
	addPasskey: vi.fn(),
	reauthenticate: vi.fn(),
	get: vi.fn(),
}));

vi.mock("@/features/auth/api/authApi", async () => {
	const actual = await vi.importActual<typeof import("@/features/auth/api/authApi")>(
		"@/features/auth/api/authApi",
	);
	return { ...actual, listCredentials, deleteCredential, addPasskey, reauthenticate };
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

import { ApiError } from "@/shared/api";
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
let links: object[];

function wrapper({ children }: { children: ReactNode }) {
	return (
		<MemoryRouter>
			<QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
		</MemoryRouter>
	);
}

const MAC = { id: "c1", device_name: "Mac", created_at: "2026-01-02T12:00:00Z" };
const IPHONE = { id: "c2", device_name: "iPhone", created_at: "2026-03-04T12:00:00Z" };
const KEY = { id: "c3", device_name: null, created_at: "2026-05-06T12:00:00Z" };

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
		return links(path);
	});
}

async function openRemoval(name: string) {
	render(<PasskeysSection />, { wrapper });
	await screen.findByText(name);
	// Remove only once the client lists are in, as they are in the app (the sidebar reads them).
	await waitFor(() => expect(queryClient.isFetching()).toBe(0));
	const row = screen.getByText(name).parentElement as HTMLElement;
	fireEvent.click(row.querySelector('button[title="Remove passkey"]') as HTMLElement);
	return screen.findByRole("dialog");
}

beforeEach(() => {
	vi.clearAllMocks();
	queryClient = new QueryClient({
		defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
	});
	links = [];
	get.mockImplementation(async (path: string) =>
		path === "/api/account/me" ? { identities: links } : [],
	);
	deleteCredential.mockResolvedValue(undefined);
	addPasskey.mockResolvedValue("c9");
	localStorage.clear();
	provideSession(signedInAs("ann"));
});

afterEach(cleanup);

describe("PasskeysSection", () => {
	it("says Loading... until the list answers", () => {
		listCredentials.mockReturnValue(new Promise(() => {}));

		render(<PasskeysSection />, { wrapper });

		expect(screen.getByText("Loading...")).toBeTruthy();
	});

	it("says an account with no passkeys has none", async () => {
		listCredentials.mockResolvedValue([]);

		render(<PasskeysSection />, { wrapper });

		expect(await screen.findByText(/No passkeys on this account/)).toBeTruthy();
		expect(screen.queryByText("Loading...")).toBeNull();
	});

	it("lists the passkeys an account has", async () => {
		listCredentials.mockResolvedValue([MAC]);

		render(<PasskeysSection />, { wrapper });

		expect(await screen.findByText("Mac")).toBeTruthy();
		expect(screen.queryByText("Loading...")).toBeNull();
	});

	it("asks before removing a passkey, and Keep it removes nothing", async () => {
		listCredentials.mockResolvedValue([MAC, IPHONE, KEY]);

		const dialog = await openRemoval("Mac");

		expect(dialog).toHaveAccessibleName("Remove the Mac passkey?");
		expect(dialog).toHaveTextContent("stops signing you in on every device that holds it");
		expect(deleteCredential).not.toHaveBeenCalled();

		fireEvent.click(screen.getByRole("button", { name: "Keep it" }));

		await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
		expect(deleteCredential).not.toHaveBeenCalled();
	});

	it("removes the passkey once the question is answered", async () => {
		listCredentials.mockResolvedValue([MAC, IPHONE, KEY]);

		await openRemoval("iPhone");
		fireEvent.click(screen.getByRole("button", { name: "Remove" }));

		await waitFor(() => expect(deleteCredential).toHaveBeenCalledWith("c2"));
		await waitFor(() => expect(screen.queryByText("iPhone")).toBeNull());
		expect(screen.getByText("Mac")).toBeTruthy();
	});

	it("takes it out of the notice of a new one with it", async () => {
		localStorage.setItem(
			"beats:passkeys-told:v1:ann",
			JSON.stringify([MAC.created_at, KEY.created_at]),
		);
		listCredentials.mockResolvedValue([MAC, IPHONE, KEY]);
		render(<NewAccessNotice />, { wrapper });
		const notice = () => screen.queryByRole("region", { name: /New passkey/ });
		await waitFor(() => expect(notice()).not.toBeNull());

		render(<PasskeysSection />, { wrapper });
		const row = (await screen.findByText("Mar 4, 2026")).parentElement as HTMLElement;
		fireEvent.click(row.querySelector('button[title="Remove passkey"]') as HTMLElement);
		fireEvent.click(await screen.findByRole("button", { name: "Remove" }));

		await waitFor(() => expect(notice()).toBeNull());
	});

	it("offers to remove the only one where a linked sign-in is left, and nowhere else", async () => {
		listCredentials.mockResolvedValue([MAC]);
		render(<PasskeysSection />, { wrapper });
		await screen.findByText("Mac");
		await waitFor(() => expect(queryClient.isFetching()).toBe(0));
		expect(screen.queryByTitle("Remove passkey")).toBeNull();
		cleanup();

		// One whose provider is gone signs nobody in, so the API keeps the passkey.
		links = [{ provider: "google", signs_in: false }];
		queryClient.clear();
		render(<PasskeysSection />, { wrapper });
		await screen.findByText("Mac");
		await waitFor(() => expect(queryClient.isFetching()).toBe(0));
		expect(screen.queryByTitle("Remove passkey")).toBeNull();
		cleanup();

		links = [{ provider: "google" }];
		expect(await openRemoval("Mac")).toHaveTextContent("sign in through single sign-on alone");
		fireEvent.click(screen.getByRole("button", { name: "Remove" }));
		expect(await screen.findByText(/No passkeys on this account/)).toBeTruthy();
	});

	it("names the passkey that will be the only one left", async () => {
		listCredentials.mockResolvedValue([MAC, IPHONE]);

		const dialog = await openRemoval("Mac");

		expect(dialog).toHaveTextContent("The iPhone passkey will be the only one left.");
	});

	it("says nothing of the last one while more than one will be left", async () => {
		listCredentials.mockResolvedValue([MAC, IPHONE, KEY]);

		const dialog = await openRemoval("Mac");

		expect(dialog).not.toHaveTextContent("only one left");
	});

	it("counts the report links still working, archived clients' too", async () => {
		listCredentials.mockResolvedValue([MAC, IPHONE, KEY]);
		withReportLinks();

		const dialog = await openRemoval("Mac");

		expect(dialog).toHaveTextContent("Your 3 report links keep working");
	});

	it("offers to add one, and re-reads the list once it is added", async () => {
		listCredentials.mockResolvedValue([MAC]);

		render(<PasskeysSection />, { wrapper });
		const add = await screen.findByRole("button", { name: /Add a passkey/ });
		listCredentials.mockResolvedValue([MAC, IPHONE]);
		fireEvent.click(add);

		await waitFor(() => expect(addPasskey).toHaveBeenCalledTimes(1));
		await screen.findByText("iPhone");
		expect(toastSuccess).toHaveBeenCalledWith("Passkey added");
	});

	it("remembers the one it adds as the person's own, and none the API refused", async () => {
		const told = () => JSON.parse(localStorage.getItem("beats:passkeys-told:v1:ann") ?? "null");
		localStorage.setItem("beats:passkeys-told:v1:ann", JSON.stringify([MAC.created_at]));
		listCredentials.mockResolvedValue([MAC]);
		addPasskey.mockRejectedValueOnce(new ApiError(400, "No.", "BAD_REQUEST"));
		render(<PasskeysSection />, { wrapper });
		const add = await screen.findByRole("button", { name: /Add a passkey/ });

		fireEvent.click(add);
		await waitFor(() => expect(toastError).toHaveBeenCalled());
		expect(told()).toEqual([MAC.created_at]);

		await waitFor(() => expect(add).toBeEnabled());
		const added = { id: "c9", device_name: "Mac", created_at: "2026-12-15T15:56:21.410903" };
		listCredentials.mockResolvedValue([MAC, added]);
		fireEvent.click(add);
		await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith("Passkey added"));
		expect(told()).toEqual([MAC.created_at, added.created_at]);
	});

	it("asks an older session to confirm with a passkey, then adds the new one", async () => {
		// A passkey outlives the session that adds it, so the API wants a recent
		// sign-in first, as it does to make an assistant token.
		listCredentials.mockResolvedValue([MAC]);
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

	it("sends an account with no passkey back through its provider", async () => {
		listCredentials.mockResolvedValue([]);
		addPasskey.mockRejectedValue(reauthRequired());

		render(<PasskeysSection />, { wrapper });
		fireEvent.click(await screen.findByRole("button", { name: /Add a passkey/ }));

		expect(await screen.findByText(/sign in again through your provider/)).toBeTruthy();
		expect(reauthenticate).not.toHaveBeenCalled();
		expect(toastError).not.toHaveBeenCalled();
	});

	it("urges a second one while there is only one", async () => {
		listCredentials.mockResolvedValue([MAC]);

		render(<PasskeysSection />, { wrapper });

		expect(await screen.findByText(/losing this one doesn't lock you out/)).toBeTruthy();
	});

	it("says nothing of a second one once there are two", async () => {
		listCredentials.mockResolvedValue([MAC, IPHONE]);

		render(<PasskeysSection />, { wrapper });

		await screen.findByText("Mac");
		expect(screen.queryByText(/losing this one doesn't lock you out/)).toBeNull();
	});

	it("says a device that already has one already has one", async () => {
		listCredentials.mockResolvedValue([MAC]);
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
		listCredentials.mockResolvedValue([MAC, IPHONE, KEY]);
		withReportLinks(() => Promise.reject(new TypeError("Failed to fetch")));

		const dialog = await openRemoval("Mac");

		expect(dialog).toHaveAccessibleName("Remove the Mac passkey?");
		expect(dialog).not.toHaveTextContent("report link");
	});
});
