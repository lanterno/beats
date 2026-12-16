/**
 * Somebody a provider vouched for and no account knows, from the question to the app:
 * nothing is made or linked before they press for it, and what they came for is there
 * at the end. Over the real session store, with only the network answered for.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const navigate = vi.fn();
vi.mock("react-router", async () => ({
	...(await vi.importActual<typeof import("react-router")>("react-router")),
	useNavigate: () => navigate,
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@simplewebauthn/browser", () => ({
	browserSupportsWebAuthn: () => true,
	startAuthentication: vi.fn(async () => ({ id: "p1" })),
	startRegistration: vi.fn(async () => ({ id: "p2" })),
}));

import {
	clearSessionToken,
	type FirstSignInWaiting,
	firstSignInWaiting,
	getSessionToken,
	keepFirstSignIn,
	setSessionToken,
} from "@/features/auth";
import { rememberReturnTo } from "@/shared/lib";
import { provideSession } from "@/shared/session";
import SignIn from "./SignIn";

const exp = Math.floor(Date.now() / 1000) + 3600;
const TOKEN = `h.${btoa(JSON.stringify({ sub: "ann", exp }))}.s`;
const AT = "2026-12-16T09:00:00Z";
const QUESTION: FirstSignInWaiting = {
	ticket: "t1",
	provider: "google",
	provider_name: "Google",
	name: "Ana",
	email: "ana@gmail.com",
	email_verified: true,
	managed: false,
	address: "kept",
	closed: null,
	claiming: false,
	askedAt: Date.now(),
};
const ME = {
	email: "ana@home.test",
	display_name: "Ana",
	identities: [{ provider: "google", linked_at: AT }],
	addresses: [{ address: "ana@gmail.com", proved_at: AT }],
};

type Answer = { status?: number; body?: unknown } | "lost";
const refusal = (status: number, code: string, detail = code) => ({
	status,
	body: { detail, code },
});
let answers: Record<string, Answer[]>;
let sent: { path: string; body: Record<string, unknown> }[];

/** The last of a path's answers stays. */
function answer(path: string): Response {
	const left = answers[path] ?? [{ status: 404, body: { detail: `nothing at ${path}` } }];
	const next = left.length > 1 ? left.shift() : left[0];
	if (!next || next === "lost") throw new TypeError("Failed to fetch");
	const { status = 200, body = {} } = next;
	return new Response(status === 204 ? null : JSON.stringify(body), { status });
}

function open(waiting: Partial<FirstSignInWaiting> = {}) {
	keepFirstSignIn({ ...QUESTION, askedAt: Date.now(), ...waiting });
	return reopen();
}
function reopen() {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	return render(
		<QueryClientProvider client={client}>
			<MemoryRouter initialEntries={["/sign-in"]}>
				<SignIn />
			</MemoryRouter>
		</QueryClientProvider>,
	);
}

const button = (name: string) => screen.queryByRole("button", { name });
const press = async (name: string) =>
	act(async () => {
		fireEvent.click(await screen.findByRole("button", { name }));
	});
const type = (label: string, value: string) =>
	fireEvent.change(screen.getByLabelText(label), { target: { value } });
const posted = (path: string) => sent.filter((s) => s.path === path).map((s) => s.body);

beforeEach(() => {
	localStorage.clear();
	sessionStorage.clear();
	clearSessionToken();
	provideSession({
		getToken: getSessionToken,
		getUserKey: () => null,
		subscribe: () => () => {},
		clear: clearSessionToken,
		signOut: async () => {},
	});
	sent = [];
	answers = {
		"/api/auth/sso/providers": [{ body: { providers: [{ id: "google", name: "Google" }] } }],
		"/api/account/me": [{ body: ME }],
		"/api/account/credentials": [{ body: [{ id: "p2", device_name: "Mac", created_at: AT }] }],
		"/api/account/credentials/start": [{ body: { options: {} } }],
		"/api/account/credentials/verify": [{ body: {} }],
		"/api/auth/login/options": [{ body: { options: {} } }],
		"/api/auth/login/verify": [{ body: { verified: true, token: TOKEN } }],
		"/api/auth/sso/create": [{ body: { token: TOKEN } }],
		"/api/auth/sso/create/code": [{ body: { ticket: "c1", resend_in_seconds: 60 } }],
		"/api/account/sso/claim": [{ status: 204 }],
	};
	vi.stubGlobal(
		"fetch",
		vi.fn(async (url: string, init?: RequestInit) => {
			const path = new URL(url, "http://here.test").pathname;
			if (init?.method === "POST") sent.push({ path, body: JSON.parse(String(init.body ?? "{}")) });
			return answer(path);
		}),
	);
});
afterEach(() => {
	cleanup();
	clearSessionToken();
	vi.unstubAllGlobals();
	navigate.mockReset();
});

describe("making an account", () => {
	it("with the address the provider keeps is one press, and leads to what they came for", async () => {
		rememberReturnTo("/organisations/join/t1");
		open();
		expect(screen.getByRole("heading")).toHaveFocus();
		expect(screen.getAllByText("ana@gmail.com").length).toBeGreaterThan(0);
		expect(sent).toEqual([]);

		await press("Create an account");
		expect(await screen.findByRole("heading")).toHaveTextContent("Your account is ready");
		expect(navigate).not.toHaveBeenCalled();
		await press("Not now");
		expect(posted("/api/auth/sso/create")).toEqual([{ ticket: "t1" }]);
		expect(navigate.mock.calls).toEqual([["/organisations/join/t1", { replace: true }]]);
		expect(getSessionToken()).toBe(TOKEN);
		expect(firstSignInWaiting()).toBeNull();
		// What the account began with is no news to this browser.
		for (const kind of ["linked-sign-ins", "addresses"])
			expect(localStorage.getItem(`beats:${kind}-told:v1:ann:own`)).toBe(JSON.stringify([AT]));
	});

	it("takes a code for any other address, and goes on at the code after a reload", async () => {
		open({ address: "code", email_verified: false });
		expect(screen.getByText(/hasn't confirmed that this address/)).toBeVisible();
		await press("Create an account");
		expect(screen.getByLabelText("Email")).toHaveValue("ana@gmail.com");
		type("Email", "ana@home.test");
		await press("Send the code");
		await screen.findByLabelText("Code");
		expect(posted("/api/auth/sso/create/code")).toEqual([
			{ ticket: "t1", address: "ana@home.test" },
		]);

		cleanup();
		reopen();
		expect(screen.getByText("ana@home.test")).toBeVisible();
		answers["/api/auth/sso/create"]?.unshift(refusal(400, "CODE_WRONG", "That isn't the code."));
		type("Code", "000000");
		await press("Confirm");
		expect(await screen.findByRole("alert")).toHaveTextContent("That isn't the code.");
		type("Code", "123456");
		await press("Confirm");
		await screen.findByText("Your account is ready");
		expect(posted("/api/auth/sso/create")[1]).toEqual({
			ticket: "t1",
			code_ticket: "c1",
			code: "123456",
		});
	});

	it("offers the other ways where the address is on an account", async () => {
		answers["/api/auth/sso/create"] = [refusal(409, "ADDRESS_ON_ACCOUNT", "It is on an account.")];
		open();
		await press("Create an account");
		expect(await screen.findByRole("alert")).toHaveTextContent("It is on an account.");
		expect(button("Create an account")).toBeNull();
		expect(button("I already have one")).not.toBeNull();
		await press("Use another address");
		expect(screen.getByLabelText("Email")).toHaveValue("");
	});

	it("starts over once the question is too old, and says why", async () => {
		answers["/api/auth/sso/create"] = ["lost", refusal(400, "SIGN_UP_OVER", "It took too long.")];
		open();
		await press("Create an account");
		expect(await screen.findByRole("alert")).toHaveTextContent("The answer got lost. Try again.");
		await press("Create an account");
		expect(await screen.findByRole("button", { name: "Continue with a passkey" })).toBeVisible();
		expect(screen.getByRole("alert")).toHaveTextContent("It took too long.");
		expect(firstSignInWaiting()).toBeNull();
	});

	it.each([
		["EMAIL_CODE_REQUIRED", "none", "Email"],
		["SIGNUPS_PAUSED", "kept", null],
	] as const)("goes by what changed since they were asked: %s", async (code, address, field) => {
		answers["/api/auth/sso/create"] = [refusal(409, code)];
		open({ address });
		await press("Create an account");
		if (field) return expect(await screen.findByLabelText(field)).toBeVisible();
		expect(await screen.findByText(/No new accounts are made/)).toHaveFocus();
		expect(button("Create an account")).toBeNull();
		expect(button("I already have one")).not.toBeNull();
	});

	it("leaves for the sign-in form, which says that it is there", async () => {
		open();
		await press("Back to sign in");
		expect(screen.getByRole("heading")).toHaveFocus();
		expect(firstSignInWaiting()).toBeNull();
	});

	it("says who else can get in with a work account, at both questions", async () => {
		open({ managed: true });
		expect(screen.getByText(/Whoever runs it can get into it/)).toBeVisible();
		await press("I already have one");
		await press("Continue with a passkey");
		expect(await screen.findByText(/Whoever runs it can get into it/)).toBeVisible();
	});
});

describe("what a new account is offered", () => {
	const makeOne = async () => {
		open();
		await press("Create an account");
		await screen.findByText("Your account is ready");
	};

	it("is a passkey, which is no news to this browser, and then the app opens", async () => {
		await makeOne();
		expect(screen.getByText(/Your Google account is the only way into it/)).toBeVisible();
		expect(button("Set up an authenticator app")).toBeNull();
		await press("Add a passkey");
		await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/app", { replace: true }));
		expect(posted("/api/account/credentials/verify")).toHaveLength(1);
		expect(localStorage.getItem("beats:passkeys-told:v1:ann:own")).toBe(JSON.stringify([AT]));
	});

	it("is an authenticator app where there is one, and its codes before anything", async () => {
		const app = { offered: true, on_since: null, goes_at: null, recovery_codes_left: 0 };
		answers["/api/account/me"] = [{ body: { ...ME, second_factor: app } }];
		answers["/api/account/second-factor/start"] = [
			{ body: { secret: "ABCDEFGH", uri: "otpauth://totp/x", setup: "sealed" } },
		];
		answers["/api/account/second-factor/turn-on"] = [
			{ body: { recovery_codes: ["AAAA-BBBB"], token: TOKEN } },
		];
		await makeOne();
		await press("Set up an authenticator app");
		await screen.findByLabelText("Code the app shows");
		const on = { ...app, on_since: AT, recovery_codes_left: 10 };
		answers["/api/account/me"] = [{ body: { ...ME, second_factor: on } }];
		type("Code the app shows", "123456");
		await press("Turn it on");
		expect(await screen.findByText("AAAA-BBBB")).toBeVisible();
		await press("I've saved them");
		expect(button("Add a passkey")).not.toBeNull();
		expect(button("Set up an authenticator app")).toBeNull();
		expect(navigate).not.toHaveBeenCalled();
	});

	it("is still there after a reload, and not for another account", async () => {
		await makeOne();
		cleanup();
		reopen();
		expect(screen.getByText("Your account is ready")).toBeVisible();
		cleanup();
		setSessionToken(`h.${btoa(JSON.stringify({ sub: "bo", exp }))}.s`);
		reopen();
		expect(navigate).toHaveBeenCalledWith("/app", { replace: true });
	});

	it("points to Settings once the sign-in is too old for it", async () => {
		answers["/api/account/credentials/start"] = [refusal(403, "REAUTH_REQUIRED")];
		await makeOne();
		await press("Add a passkey");
		expect(await screen.findByRole("alert")).toHaveTextContent("You can do it in Settings");
		expect(button("Not now")).toBeEnabled();
	});
});

describe("linking it to the account they have", () => {
	const signInFirst = async () => {
		await press("I already have one");
		expect(screen.getByRole("heading")).toHaveTextContent("Sign in to the account you have");
		await press("Continue with a passkey");
		await screen.findByText("ana@home.test");
	};

	it("waits for a press that says so, once they are signed in, with both named", async () => {
		rememberReturnTo("/projects/p1");
		open();
		await signInFirst();
		expect(screen.getByRole("heading")).toHaveTextContent("Let this Google account open your");
		expect(screen.getByText("ana@gmail.com")).toBeVisible();
		expect(posted("/api/account/sso/claim")).toEqual([]);
		expect(navigate).not.toHaveBeenCalled();

		await press("Link it");
		await vi.waitFor(() => expect(navigate).toHaveBeenCalled());
		expect(posted("/api/account/sso/claim")).toEqual([{ ticket: "t1" }]);
		expect(navigate.mock.calls).toEqual([["/projects/p1", { replace: true }]]);
		expect(localStorage.getItem("beats:linked-sign-ins-told:v1:ann:own")).toBe(
			JSON.stringify([AT]),
		);
	});

	it("links nothing for somebody who would rather not", async () => {
		open();
		await signInFirst();
		await press("Not now");
		await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/app", { replace: true }));
		expect(posted("/api/account/sso/claim")).toEqual([]);
		expect(firstSignInWaiting()).toBeNull();
	});

	it("can't be pressed before they can see which account it is", async () => {
		answers["/api/account/me"] = ["lost"];
		open();
		await press("I already have one");
		await press("Continue with a passkey");
		expect(await screen.findByText(/couldn't be read/)).toBeVisible();
		expect(button("Link it")).toBeDisabled();
	});

	it.each([
		[refusal(403, "REAUTH_REQUIRED"), "link it in Settings"],
		[refusal(409, "SSO_PROVIDER_LINKED", "Another is linked."), "Another is linked."],
	])("says why it can't be, and goes on", async (no, said) => {
		answers["/api/account/sso/claim"] = [no];
		open();
		await signInFirst();
		await press("Link it");
		expect(await screen.findByRole("status")).toHaveTextContent(said);
		await act(async () => fireEvent.click(screen.getByRole("button")));
		expect(navigate).toHaveBeenCalledWith("/app", { replace: true });
	});

	it("is tried again where the answer got lost", async () => {
		answers["/api/account/sso/claim"]?.unshift("lost");
		open();
		await signInFirst();
		await press("Link it");
		expect(await screen.findByRole("alert")).toHaveTextContent("The answer got lost");
		await press("Link it");
		await vi.waitFor(() => expect(navigate).toHaveBeenCalled());
	});

	it("goes back to the question, and offers another account there", async () => {
		open();
		await press("I already have one");
		expect(await screen.findByRole("button", { name: "Use another Google account" })).toBeVisible();
		expect(button("Create an account")).toBeNull();
		await press("Back");
		expect(button("I already have one")).not.toBeNull();
	});

	it("passes no name off as an address", () => {
		open({ name: "ana@home.test", email: null, address: "code" });
		expect(screen.getByText("Calls itself ana@home.test")).toBeVisible();
		expect(screen.getByText(/anybody can call themselves that/)).toBeVisible();
	});

	it("is not offered where nothing says whose it is", () => {
		open({ name: null, email: null, address: "none" });
		expect(button("I already have one")).toBeNull();
		expect(screen.getByText(/link it in Settings/)).toBeVisible();
	});
});
