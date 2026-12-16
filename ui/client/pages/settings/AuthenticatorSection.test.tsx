/**
 * The recovery codes are shown once. The account is read again while they are, and
 * says the app is on, so what is pinned is that they stay until the person has them.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
	startAppSetup: vi.fn(),
	turnOnApp: vi.fn(),
	newRecoveryCodes: vi.fn(),
	actOnAppWithCode: vi.fn(),
	actOnWayIn: vi.fn(),
	sendConfirmCode: vi.fn(),
	get: vi.fn(),
}));
vi.mock("@/features/auth/api/authApi", async () => {
	const actual = await vi.importActual<typeof import("@/features/auth/api/authApi")>(
		"@/features/auth/api/authApi",
	);
	const { get, ...mocked } = api;
	return { ...actual, ...mocked };
});
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get: api.get };
});
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

import type { SecondFactorInfo, WayIn } from "@/features/auth";
import { ApiError } from "@/shared/api";
import { provideSession } from "@/shared/session";
import { AuthenticatorSection } from "./AuthenticatorSection";

const SINCE = "2026-05-01T12:00:00Z";
const CODES = ["AAAA-BBBB-CCCC-DDDD", "EEEE-FFFF-GGGG-HHHH"];
const OFF: SecondFactorInfo = {
	offered: true,
	on_since: null,
	goes_at: null,
	goes_now_with: [],
	recovery_codes_left: 0,
};
const ON = { ...OFF, on_since: SINCE, recovery_codes_left: 10 };
const way = (kind: WayIn["kind"], id: string, name: string): WayIn => ({
	kind,
	id,
	name,
	provider_name: kind === "provider" ? "Google" : null,
	added_at: "2026-01-02T12:00:00Z",
	signs_in: true,
	confirms: true,
	only: false,
	goes_now_with: [],
	goes_at: null,
});

let app: SecondFactorInfo | undefined;

async function open() {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	const { container } = render(
		<QueryClientProvider client={client}>
			<AuthenticatorSection />
		</QueryClientProvider>,
	);
	await waitFor(() => expect(client.isFetching()).toBe(0));
	return container;
}
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const type = (label: string, value: string) =>
	fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(() => {
	vi.clearAllMocks();
	localStorage.clear();
	app = OFF;
	api.get.mockImplementation(async () => ({
		identities: [],
		ways_in: [way("passkey", "c1", "Mac"), way("provider", "google", "ann@gmail.com")],
		second_factor: app,
	}));
	api.startAppSetup.mockResolvedValue({
		secret: "ABCDEFGH",
		uri: "otpauth://totp/x?secret=ABCDEFGH",
		setup: "sealed",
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

it.each([
	["the account has nothing that would ask for its code", { ...OFF, offered: false }],
	["the API is from before there was one", undefined],
])("is not there where %s", async (_, info) => {
	app = info;
	expect(await open()).toBeEmptyDOMElement();
});

it("can still be turned off where it would not be offered", async () => {
	app = { ...ON, offered: false };
	await open();
	expect(await screen.findByRole("button", { name: "Turn it off" })).toBeTruthy();
});

it("is turned on with a code, and shows the recovery codes until they are saved", async () => {
	localStorage.setItem("beats:authenticator-apps-told:v1:ann", "[]");
	await open();
	press("Set it up");
	await screen.findByLabelText("Code the app shows");

	api.turnOnApp.mockRejectedValueOnce(new ApiError(400, "That isn't the code.", "CODE_WRONG"));
	type("Code the app shows", "000000");
	press("Turn it on");
	expect(await screen.findByRole("alert")).toHaveTextContent("That isn't the code.");

	api.turnOnApp.mockImplementationOnce(async () => {
		app = ON;
		return CODES;
	});
	type("Code the app shows", "123456");
	press("Turn it on");
	const list = await screen.findByRole("list", { name: "Recovery codes" });
	expect(within(list).getAllByRole("listitem")).toHaveLength(2);
	expect(api.turnOnApp).toHaveBeenLastCalledWith("sealed", "123456");
	// Read again by now, as on, and no news to this browser.
	await waitFor(() =>
		expect(localStorage.getItem("beats:authenticator-apps-told:v1:ann")).toBe(
			JSON.stringify([SINCE]),
		),
	);
	expect(screen.getByText(CODES[0])).toBeTruthy();

	press("I've saved them");
	expect(await screen.findByText(/On since May 1, 2026/)).toBeTruthy();
	expect(screen.queryByText(CODES[0])).toBeNull();
});

it("begins again with another secret once the setup took too long", async () => {
	await open();
	press("Set it up");
	await screen.findByLabelText("Code the app shows");
	api.turnOnApp.mockRejectedValueOnce(
		new ApiError(400, "That took too long. Start again.", "SETUP_EXPIRED"),
	);
	type("Code the app shows", "123456");
	press("Turn it on");
	expect(await screen.findByRole("button", { name: "Set it up" })).toBeTruthy();
	expect(screen.getByRole("alert")).toHaveTextContent("That took too long.");
});

it("makes new recovery codes for a code", async () => {
	app = { ...ON, recovery_codes_left: 1 };
	await open();
	expect(await screen.findByText("1 recovery code left")).toBeTruthy();
	press("New recovery codes");
	api.newRecoveryCodes.mockResolvedValueOnce(CODES);
	type("Code from your app", "123456");
	press("Make new codes");
	expect(await screen.findByText(CODES[1])).toBeTruthy();
	expect(api.newRecoveryCodes).toHaveBeenCalledWith("123456");
});

it("goes off at once with a code, and says what else does that and what waits", async () => {
	app = { ...ON, goes_now_with: ["c1"] };
	localStorage.setItem("beats:authenticator-apps-told:v1:ann", JSON.stringify([SINCE]));
	await open();
	await screen.findByText(/On since/);
	press("Turn it off");
	const dialog = await screen.findByRole("dialog");
	expect(dialog).toHaveTextContent(
		"Confirm with a code from the app or the Mac passkey and it goes off at once. With anything else it goes off in seven days",
	);
	press("Turn off with a code");
	api.actOnAppWithCode.mockImplementationOnce(async () => {
		app = OFF;
	});
	type("Code from your app", "123456");
	press("Turn off with the code");
	expect(await screen.findByRole("button", { name: "Set it up" })).toBeTruthy();
	expect(api.actOnAppWithCode).toHaveBeenCalledWith("remove", "123456");
	expect(api.actOnWayIn).not.toHaveBeenCalled();
	// Nobody has to be told of what they did here.
	expect(localStorage.getItem("beats:authenticator-apps-told:v1:ann")).toContain(`"off:${SINCE}"`);
});

it("shows when it goes off, and is kept with a passkey", async () => {
	app = { ...ON, goes_at: "2026-12-23T12:00:00Z" };
	await open();
	expect(await screen.findByText(/Goes off on Dec 23, 2026/)).toBeTruthy();
	press("Keep it");
	await screen.findByRole("dialog");
	const kept = { act: "keep", kind: "second_factor", id: "app" };
	api.actOnWayIn.mockImplementationOnce(async () => {
		app = ON;
		return { act: kept, goes_at: null };
	});
	press("Keep it with my passkey");
	await waitFor(() => expect(screen.queryByText(/Goes off on/)).toBeNull());
	expect(api.actOnWayIn).toHaveBeenCalledWith(kept);
});

it("says why no mail went, after a wrong code from the app", async () => {
	app = ON;
	api.get.mockImplementation(async () => ({
		identities: [],
		ways_in: [way("address", "ana@home.test", "ana@home.test")],
		second_factor: app,
	}));
	api.actOnAppWithCode.mockRejectedValue(new ApiError(400, "Not that one.", "CODE_WRONG"));
	api.sendConfirmCode.mockRejectedValue(new ApiError(409, "No mail today.", "MAIL_FAILED"));
	await open();
	press("Turn it off");
	await screen.findByRole("dialog");
	type("Code from your app", "123456");
	press("Turn off with the code");
	expect(await screen.findByText("Not that one.")).toBeVisible();
	press("Turn off with a code to ana@home.test");
	expect(await screen.findByText("No mail today.")).toBeVisible();
	expect(screen.queryByText("Not that one.")).toBeNull();
});
