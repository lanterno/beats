/**
 * The page providers send the browser back to. What matters is what it
 * refuses: a callback this tab didn't start never reaches the API, since
 * finishing it would sign this browser into someone else's account.
 * `takeSsoState` is the real one, over jsdom's sessionStorage.
 */
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const navigate = vi.fn();
vi.mock("react-router", async () => {
	const actual = await vi.importActual<typeof import("react-router")>("react-router");
	return { ...actual, useNavigate: () => navigate };
});

const { toastSuccess } = vi.hoisted(() => ({ toastSuccess: vi.fn() }));
vi.mock("sonner", () => ({ toast: { success: toastSuccess } }));

vi.mock("@/features/auth", async () => {
	const actual = await vi.importActual<typeof import("@/features/auth")>("@/features/auth");
	return {
		...actual,
		completeSso: vi.fn(),
		getCurrentUser: vi.fn(() => Promise.resolve({ email: "a@x.com", display_name: "A" })),
		setSessionToken: vi.fn(),
		setUser: vi.fn(),
		useAuth: () => ({ isAuthenticated: false, isLoading: false }),
	};
});

import { completeSso, getCurrentUser, setSessionToken } from "@/features/auth";
import { rememberReturnTo } from "@/shared/lib";
import { provideSession } from "@/shared/session";
import SsoCallback from "./SsoCallback";

const STATE_KEY = "beats.sso.state";

function arriveWith(query: string) {
	window.history.replaceState({}, "", `/auth/callback?${query}`);
	render(
		<MemoryRouter>
			<SsoCallback />
		</MemoryRouter>,
	);
}

function provideToken(token: string | null) {
	provideSession({
		getToken: () => token,
		getUserKey: () => null,
		subscribe: () => () => {},
		clear: () => {},
		signOut: async () => {},
	});
}
const signIn = () => provideToken(`h.${btoa(JSON.stringify({ sub: "ann" }))}.s`);

beforeEach(() => {
	sessionStorage.clear();
	provideToken(null);
});
afterEach(() => {
	cleanup();
	vi.clearAllMocks();
});

describe("SsoCallback", () => {
	it("finishes a sign-in this tab started, and opens the app", async () => {
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue({
			intent: "sign_in",
			provider: "google",
			token: "session",
			created: false,
		});
		// A sign-up left at its code is over once they are in.
		sessionStorage.setItem("beats.sign-up", "{}");
		arriveWith("code=c1&state=s1");

		await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/app", { replace: true }));
		expect(completeSso).toHaveBeenCalledWith("c1", "s1");
		expect(setSessionToken).toHaveBeenCalledWith("session");
		expect(sessionStorage.getItem("beats.sign-up")).toBeNull();
		// The code doesn't stay in the address bar or the history.
		expect(window.location.search).toBe("");
	});

	it("returns a link to Settings", async () => {
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue({
			intent: "link",
			provider: "google",
			token: null,
			created: false,
		});
		arriveWith("code=c1&state=s1");

		await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/settings", { replace: true }));
		expect(setSessionToken).not.toHaveBeenCalled();
	});

	it.each([
		["with the sign-in renewed", { token: "renewed" }, "Carry on where you were"],
		[
			"with what they confirmed done",
			{
				token: null,
				done: {
					act: { act: "remove", kind: "passkey", id: "p1" },
					goes_at: "2026-12-23T12:00:00Z",
				},
			},
			"It goes on Dec 23, 2026",
		],
	] as const)("takes who confirmed it's them back to their page, %s", async (_, answer, said) => {
		sessionStorage.setItem(STATE_KEY, "s1");
		rememberReturnTo("/settings?tab=security");
		vi.mocked(completeSso).mockResolvedValue({
			intent: "confirm",
			provider: "google",
			created: false,
			...answer,
		});
		arriveWith("code=c1&state=s1");

		await vi.waitFor(() =>
			expect(navigate).toHaveBeenCalledWith("/settings?tab=security", { replace: true }),
		);
		expect(toastSuccess).toHaveBeenCalledWith(expect.stringContaining(said));
		// Only a token the API gave replaces the one in hand.
		expect(vi.mocked(setSessionToken).mock.calls).toEqual(answer.token ? [["renewed"]] : []);
	});

	it.each([
		["a link it finished", { intent: "link", token: null, created: false }],
		["the one an account was made with", { intent: "sign_in", token: "s", created: true }],
	] as const)("remembers %s as the person's own", async (_, answer) => {
		signIn();
		const told = "beats:linked-sign-ins-told:v1:ann";
		localStorage.setItem(told, "[]");
		const at = "2026-12-15T15:56:21.410903+00:00";
		const identity = { provider_name: "", name: null, email: null };
		vi.mocked(getCurrentUser).mockResolvedValueOnce({
			email: "a@x.com",
			display_name: "A",
			sso_provisioned: false,
			ways_in: [],
			identities: [
				{ ...identity, provider: "microsoft", linked_at: "2026-01-01T00:00:00+00:00" },
				{ ...identity, provider: "google", linked_at: at },
			],
		});
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue({ ...answer, provider: "google" });
		arriveWith("code=c1&state=s1");

		await vi.waitFor(() => expect(navigate).toHaveBeenCalled());
		expect(localStorage.getItem(told)).toBe(JSON.stringify([at]));
	});

	it("refuses a callback with another state, without asking the API", async () => {
		sessionStorage.setItem(STATE_KEY, "mine");
		arriveWith("code=theirs&state=theirs");

		expect(await screen.findByText(/wasn't started here/i)).toBeTruthy();
		expect(completeSso).not.toHaveBeenCalled();
	});

	it("refuses a callback when this tab started nothing", async () => {
		arriveWith("code=c1&state=s1");
		expect(await screen.findByText(/wasn't started here/i)).toBeTruthy();
		expect(completeSso).not.toHaveBeenCalled();
	});

	it("says a cancelled sign-in was cancelled", async () => {
		sessionStorage.setItem(STATE_KEY, "s1");
		arriveWith("error=access_denied&state=s1");
		expect(await screen.findByText(/cancelled/i)).toBeTruthy();
		expect(completeSso).not.toHaveBeenCalled();
	});

	it("leads somebody signed in back to the page they left, when it fails", async () => {
		// An assistant's request is in that page's address, and nothing else leads to it.
		signIn();
		rememberReturnTo("/connect-assistant?client_id=x");
		sessionStorage.setItem(STATE_KEY, "s1");
		arriveWith("error=access_denied&state=s1");
		const back = await screen.findByRole("link", { name: "Back to where you were" });
		expect(back).toHaveAttribute("href", "/connect-assistant?client_id=x");
	});

	it("shows the API's reason when it refuses", async () => {
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockRejectedValue(new Error("No account is linked to this identity."));
		arriveWith("code=c1&state=s1");
		expect(await screen.findByText(/No account is linked/i)).toBeTruthy();
		expect(screen.getByRole("link", { name: /Back to sign in/i })).toBeTruthy();
	});
});
