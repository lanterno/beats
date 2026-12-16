/**
 * Somebody whose only way in is an address has nothing else to confirm it's them with,
 * so a code sent there has to do, over a reload of a phone that went to the mail. Their
 * removal may wait a week, and then "Removed" would be a lie.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const { get, post, postForToken } = vi.hoisted(() => ({
	get: vi.fn(),
	post: vi.fn(),
	postForToken: vi.fn(),
}));
vi.mock("@/shared/api", async () => ({
	...(await vi.importActual<typeof import("@/shared/api")>("@/shared/api")),
	get,
	post,
	postForToken,
}));
const { error, success } = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn() }));
vi.mock("sonner", () => ({ toast: { error, success } }));
vi.mock("@simplewebauthn/browser", () => ({
	startRegistration: vi.fn(async () => ({ id: "c9" })),
}));

import type { WayIn } from "@/features/auth";
import { ApiError } from "@/shared/api";
import { provideSession } from "@/shared/session";
import { PasskeysSection } from "./PasskeysSection";

const ADDRESS = "ana@home.test";
const way = (kind: WayIn["kind"], id: string, added_at: string): WayIn => ({
	kind,
	id,
	name: id,
	provider_name: null,
	added_at,
	signs_in: true,
	confirms: true,
	only: false,
	goes_now_with: [],
	goes_at: null,
});
const MAIL = way("address", ADDRESS, "2026-12-10T10:00:00Z");
const MAC = way("passkey", "Mac", "2026-12-01T10:00:00Z");
const REMOVAL = { act: "remove", kind: "passkey", id: "Mac" };

let ways: WayIn[];
let fresh: boolean;
let verify: () => unknown;

function open() {
	cleanup();
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	render(
		<MemoryRouter>
			<QueryClientProvider client={client}>
				<PasskeysSection />
			</QueryClientProvider>
		</MemoryRouter>,
	);
}
const press = async (name: string | RegExp) =>
	fireEvent.click(await screen.findByRole("button", { name }));
async function typeCode() {
	fireEvent.change(await screen.findByLabelText("Code"), { target: { value: "1234 5678" } });
	await press("Confirm");
}
const asked = () => post.mock.calls.filter(([path]) => path === "/api/account/reauth/email");
async function askToRemove() {
	const row = (await screen.findByText("Mac")).closest("li") as HTMLElement;
	await waitFor(() => fireEvent.click(within(row).getByTitle("Remove passkey")));
	await press(`Remove with a code to ${ADDRESS}`);
}

beforeEach(() => {
	vi.clearAllMocks();
	localStorage.clear();
	sessionStorage.clear();
	ways = [MAIL];
	fresh = false;
	verify = () => ({ token: null, done: { act: REMOVAL, goes_at: "2026-12-23T12:00:00Z" } });
	get.mockImplementation(async (path: string) =>
		path === "/api/account/me" ? { identities: [], ways_in: ways, addresses: [] } : [],
	);
	postForToken.mockImplementation(async () => {
		fresh = true;
		return { token: "next" };
	});
	post.mockImplementation(async (path: string) => {
		if (path === "/api/account/reauth/email") return { ticket: "t1", resend_in_seconds: 60 };
		if (path === "/api/account/reauth/email/verify") return verify();
		if (!fresh) throw new ApiError(403, "Sign in again.", "REAUTH_REQUIRED");
		return path.endsWith("/start") ? { options: {} } : {};
	});
	provideSession({
		getToken: () => `h.${btoa(JSON.stringify({ sub: "ann" }))}.s`,
		getUserKey: () => null,
		subscribe: () => () => {},
		clear: () => {},
		signOut: async () => {},
	});
});
afterEach(cleanup);

it("renews the sign-in of an account with an address alone, over a reload", async () => {
	open();
	await press("Add a passkey");
	await press(`Use a code to ${ADDRESS}`);
	await screen.findByLabelText("Code");

	open();
	await press("Add a passkey");
	await typeCode();
	await waitFor(() => expect(success).toHaveBeenCalledWith("Passkey added"));
	const body = { ticket: "t1", code: "1234 5678" };
	expect(postForToken.mock.calls[0].slice(0, 2)).toEqual([
		"/api/account/reauth/email/verify",
		body,
	]);
	expect(asked()).toHaveLength(1);
});

it("says the day where a removal signed for so waits", async () => {
	ways = [MAC, MAIL];
	open();
	await askToRemove();
	await typeCode();
	await waitFor(() =>
		expect(success).toHaveBeenCalledWith(expect.stringContaining("It goes on Dec 23, 2026")),
	);
	expect(post).toHaveBeenCalledWith("/api/account/reauth/email/verify", {
		ticket: "t1",
		code: "1234 5678",
		act: REMOVAL,
	});
});

it("asks for no code before it is chosen where something is to go, though one waits", async () => {
	ways = [MAC, MAIL];
	open();
	await askToRemove();
	await screen.findByLabelText("Code");

	open();
	const row = (await screen.findByText("Mac")).closest("li") as HTMLElement;
	fireEvent.click(within(row).getByTitle("Remove passkey"));
	await screen.findByRole("button", { name: "Remove with my passkey" });
	expect(screen.queryByLabelText("Code")).toBeNull();
	// And once it is, the one that waits will do.
	await press(`Remove with a code to ${ADDRESS}`);
	await typeCode();
	await waitFor(() => expect(success).toHaveBeenCalled());
	expect(asked()).toHaveLength(1);
});

it("sends another where the one that waited is over", async () => {
	open();
	await press("Add a passkey");
	await press(`Use a code to ${ADDRESS}`);
	await screen.findByLabelText("Code");

	vi.spyOn(Date, "now").mockReturnValue(Date.now() + 11 * 60_000);
	open();
	await press("Add a passkey");
	await press(`Use a code to ${ADDRESS}`);
	await screen.findByLabelText("Code");
	expect(asked()).toHaveLength(2);
	vi.mocked(Date.now).mockRestore();
});

it("keeps a wrong code's dialog, and leaves it where the act itself was refused", async () => {
	ways = [MAC, MAIL];
	open();
	await askToRemove();
	verify = () => {
		throw new ApiError(400, "That isn't the code.", "CODE_WRONG");
	};
	await typeCode();
	expect(await screen.findByRole("alert")).toHaveTextContent("That isn't the code.");

	verify = () => {
		throw new ApiError(409, "It is your only way in.", "ONLY_WAY_IN");
	};
	await typeCode();
	await waitFor(() => expect(error).toHaveBeenCalledWith("It is your only way in."));
	expect(screen.queryByRole("dialog")).toBeNull();
});
