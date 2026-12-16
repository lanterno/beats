/**
 * The page providers send the browser back to. What matters is what it
 * refuses: a callback this tab didn't start never reaches the API, since
 * finishing it would sign this browser into someone else's account.
 * `takeSsoState` is the real one, over jsdom's sessionStorage.
 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const navigate = vi.fn();
vi.mock("react-router", async () => {
	const actual = await vi.importActual<typeof import("react-router")>("react-router");
	return { ...actual, useNavigate: () => navigate };
});

const { toastSuccess } = vi.hoisted(() => ({ toastSuccess: vi.fn() }));
vi.mock("sonner", () => ({ toast: { success: toastSuccess } }));

vi.mock("@/features/auth/stores/authStore", async () => ({
	...(await vi.importActual<typeof import("@/features/auth/stores/authStore")>(
		"@/features/auth/stores/authStore",
	)),
	setSessionToken: vi.fn(),
	setUser: vi.fn(),
	useAuth: () => ({ isAuthenticated: false, isLoading: false }),
}));

const { finishSignIn, turnOffSigningIn } = vi.hoisted(() => ({
	finishSignIn: vi.fn(),
	turnOffSigningIn: vi.fn(),
}));
vi.mock("@/features/auth/api/authApi", async () => {
	const actual = await vi.importActual<typeof import("@/features/auth/api/authApi")>(
		"@/features/auth/api/authApi",
	);
	return {
		...actual,
		completeSso: vi.fn(),
		getCurrentUser: vi.fn(async () => ({ email: "a@x.com", display_name: "A", identities: [] })),
		finishSignIn,
		turnOffSigningIn,
	};
});

import { completeSso, firstSignInWaiting, getCurrentUser, setSessionToken } from "@/features/auth";
import { ApiError } from "@/shared/api";
import { rememberReturnTo, takeReturnTo } from "@/shared/lib";
import { provideSession } from "@/shared/session";
import SsoCallback from "./SsoCallback";

const STATE_KEY = "beats.sso.state";

function arriveWith(query: string, at = "/auth/callback/google") {
	window.history.replaceState({}, "", `${at}?${query}`);
	render(
		<MemoryRouter initialEntries={[at]}>
			<Routes>
				<Route path="/auth/callback/:provider?" element={<SsoCallback />} />
			</Routes>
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

const FIRST_TIME = {
	intent: "sign_in" as const,
	provider: "google",
	token: null,
	first_time: {
		ticket: "t1",
		provider_name: "Google",
		name: null,
		email: "ana@gmail.com",
		email_verified: true,
		managed: false,
		address: "kept" as const,
		closed: null,
	},
};

describe("SsoCallback", () => {
	it("finishes a sign-in this tab started, and opens the app", async () => {
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue({
			intent: "sign_in",
			provider: "google",
			token: "session",
		});
		// A sign-up left at its code is over once they are in.
		sessionStorage.setItem("beats.sign-up", "{}");
		arriveWith("code=c1&state=s1&iss=https%3A%2F%2Faccounts.google.com");

		await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/app", { replace: true }));
		const cameBack = { provider: "google", iss: "https://accounts.google.com" };
		expect(completeSso).toHaveBeenCalledWith("c1", "s1", cameBack);
		expect(setSessionToken).toHaveBeenCalledWith("session");
		expect(sessionStorage.getItem("beats.sign-up")).toBeNull();
		// The code doesn't stay in the address bar or the history.
		expect(window.location.search).toBe("");
	});

	it("takes somebody no account knows to the question", async () => {
		rememberReturnTo("/projects/p1");
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue(FIRST_TIME);
		arriveWith("code=c1&state=s1");

		await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/sign-in", { replace: true }));
		expect(setSessionToken).not.toHaveBeenCalled();
		expect(firstSignInWaiting()).toMatchObject({
			ticket: "t1",
			provider: "google",
			claiming: false,
		});
	});

	it("doesn't let somebody no account knows into the account signed in here", async () => {
		signIn();
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue(FIRST_TIME);
		arriveWith("code=c1&state=s1");

		expect(await screen.findByText(/this browser is signed in to another one/)).toBeTruthy();
		expect(navigate).not.toHaveBeenCalled();
		expect(firstSignInWaiting()).toBeNull();
	});

	it.each([
		["a session", { token: "s" }],
		["a second step", { token: null, second_factor: { ticket: "t2", goes_now: false } }],
	])("asks no more about the wrong account once the right one there gave %s", async (_, answer) => {
		const claiming = { ticket: "t1", provider: "google", claiming: true, askedAt: Date.now() };
		sessionStorage.setItem("beats.first-sign-in", JSON.stringify(claiming));
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue({
			intent: "sign_in",
			provider: "google",
			...answer,
		});
		arriveWith("code=c1&state=s1");
		await vi.waitFor(() => expect(firstSignInWaiting()).toBeNull());
	});

	it("takes who signed in to claim another back there, with their page kept", async () => {
		rememberReturnTo("/projects/p1");
		const claiming = { ticket: "t1", provider: "google", claiming: true, askedAt: Date.now() };
		sessionStorage.setItem("beats.first-sign-in", JSON.stringify(claiming));
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue({ intent: "sign_in", provider: "x", token: "s" });
		arriveWith("code=c1&state=s1", "/auth/callback/x");

		await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/sign-in", { replace: true }));
		expect(firstSignInWaiting()).toMatchObject({ ticket: "t1" });
		expect(takeReturnTo()).toBe("/projects/p1");
	});

	it("returns a link to Settings", async () => {
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue({
			intent: "link",
			provider: "google",
			token: null,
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

	it("says nothing of who sent the browser back where the address doesn't", async () => {
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockRejectedValue(new Error("no"));
		arriveWith("code=c1&state=s1", "/auth/callback");
		await screen.findByText("no");
		expect(completeSso).toHaveBeenCalledWith("c1", "s1", { provider: null, iss: null });
	});

	it("remembers a link it finished as the person's own", async () => {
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
		vi.mocked(completeSso).mockResolvedValue({ intent: "link", token: null, provider: "google" });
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

	it("never repeats what the address says of an error", async () => {
		arriveWith("error=application_suspended&error_description=Call+555+0100&state=s1");
		expect(await screen.findByText(/couldn't sign you in/i)).toBeTruthy();
		expect(screen.queryByText(/555/)).toBeNull();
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

describe("SsoCallback, for an account with an authenticator app", () => {
	const type = (label: string, code: string) =>
		fireEvent.change(screen.getByLabelText(label), { target: { value: code } });
	const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
	const arriveAtTheStep = async (goes_now = false) => {
		sessionStorage.setItem(STATE_KEY, "s1");
		vi.mocked(completeSso).mockResolvedValue({
			intent: "sign_in",
			provider: "google",
			token: null,
			second_factor: { ticket: "t1", goes_now },
		});
		arriveWith("code=c1&state=s1");
		await screen.findByLabelText("Code from your app");
	};

	it("asks for a code first, and then opens the page they came for", async () => {
		rememberReturnTo("/projects/p1");
		await arriveAtTheStep();
		expect(setSessionToken).not.toHaveBeenCalled();
		expect(navigate).not.toHaveBeenCalled();

		finishSignIn.mockRejectedValueOnce(new ApiError(400, "That isn't the code.", "CODE_WRONG"));
		type("Code from your app", "000000");
		press("Sign in");
		expect(await screen.findByRole("alert")).toHaveTextContent("That isn't the code.");

		finishSignIn.mockResolvedValueOnce("session");
		type("Code from your app", "123456");
		press("Sign in");
		await vi.waitFor(() =>
			expect(navigate).toHaveBeenCalledWith("/projects/p1", { replace: true }),
		);
		expect(finishSignIn).toHaveBeenLastCalledWith("t1", "123456");
		expect(setSessionToken).toHaveBeenCalledWith("session");
		expect(sessionStorage.getItem("beats.second-step")).toBeNull();
	});

	it("goes on after a reload, which finds no answer in the address", async () => {
		await arriveAtTheStep();
		cleanup();
		arriveWith("");
		finishSignIn.mockResolvedValueOnce("session");
		press("Use a recovery code");
		type("Recovery code", "AAAA-BBBB");
		press("Sign in");
		await vi.waitFor(() => expect(finishSignIn).toHaveBeenCalledWith("t1", "AAAA-BBBB"));
		expect(completeSso).toHaveBeenCalledTimes(1);
	});

	it("starts over once the sign-in is no longer good, and keeps nothing of it", async () => {
		await arriveAtTheStep();
		finishSignIn.mockRejectedValueOnce(
			new ApiError(400, "This sign-in is no longer good. Start again.", "SECOND_FACTOR_EXPIRED"),
		);
		type("Code from your app", "000000");
		press("Sign in");
		expect(await screen.findByText(/no longer good/)).toBeTruthy();
		expect(sessionStorage.getItem("beats.second-step")).toBeNull();
		press("Back to sign in");
		expect(navigate).toHaveBeenCalledWith("/sign-in", { replace: true });
	});

	it.each([
		[true, null, "Turn the app off", "The authenticator app is off."],
		[false, "2026-12-23T12:00:00Z", "Turn the app off in seven days", "goes off on Dec 23, 2026"],
	])("lets somebody with no code turn it off (at once: %s)", async (now, at, button, said) => {
		await arriveAtTheStep(now);
		turnOffSigningIn.mockResolvedValueOnce(at);
		press(/^I have no code/);
		expect(turnOffSigningIn).not.toHaveBeenCalled();
		press(button);
		expect(await screen.findByRole("status")).toHaveTextContent(said);
		expect(turnOffSigningIn).toHaveBeenCalledWith("t1");
		expect(setSessionToken).not.toHaveBeenCalled();
	});
});
