/**
 * Signing in by a code sent to an address, from the box to the app: what each answer to
 * a right code leads to, that a reload at any step goes on there (reading the mail is
 * one, on a phone), and that nobody is let into an account they did not mean. Over the
 * real session store, with only the network answered for.
 */
import { cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const navigate = vi.fn();
vi.mock("react-router", async () => ({
	...(await vi.importActual<typeof import("react-router")>("react-router")),
	useNavigate: () => navigate,
}));
const { info, success } = vi.hoisted(() => ({ info: vi.fn(), success: vi.fn() }));
vi.mock("sonner", () => ({ toast: { info, success, error: vi.fn() } }));
const passkeys = vi.hoisted(() => ({ here: true }));
vi.mock("@simplewebauthn/browser", () => ({
	browserSupportsWebAuthn: () => passkeys.here,
	startAuthentication: vi.fn(async () => ({ id: "p1" })),
}));

import {
	clearSessionToken,
	emailSignInWaiting,
	firstSignInWaiting,
	getSessionToken,
	keepFirstSignIn,
} from "@/features/auth";
import { rememberReturnTo } from "@/shared/lib";
import {
	AT,
	answers,
	button,
	EXP,
	posted,
	press,
	refusal,
	reopen,
	setUp,
	TOKEN,
	tearDown,
	type,
} from "./signInHelpers";

const ADDRESS = "ana@home.test";
const answer = (fields: object) => ({
	body: { token: null, second_factor: null, first_time: null, ...fields },
});
const NEW = { first_time: { closed: null, unconfirmed: false } };
const VERIFY = "/api/auth/email/verify";

beforeEach(() => {
	passkeys.here = true;
	setUp({
		"/api/auth/sso/providers": [{ body: { providers: [{ id: "google", name: "Google" }] } }],
		"/api/auth/email": [{ body: { offered: true } }],
		"/api/auth/email/start": [{ body: { ticket: "t1", resend_in_seconds: 60 } }],
		[VERIFY]: [answer({ token: TOKEN })],
		"/api/auth/email/create": [{ body: { token: TOKEN } }],
		"/api/auth/second-factor": [{ body: { token: TOKEN } }],
		"/api/auth/login/options": [{ body: { options: {} } }],
		"/api/auth/login/verify": [{ body: { verified: true, token: TOKEN } }],
		"/api/account/addresses/claim": [
			{ body: { address: ADDRESS, proved_at: AT, signs_in_since: AT } },
		],
		"/api/account/me": [
			{
				body: {
					email: "ana@work.test",
					display_name: "Ana",
					identities: [],
					addresses: [{ address: ADDRESS, proved_at: AT, signs_in_since: AT }],
				},
			},
		],
	});
});
afterEach(() => {
	tearDown();
	navigate.mockReset();
	vi.clearAllMocks();
});

async function askForCode() {
	await screen.findByRole("button", { name: "Email me a code" });
	type("Email", ` ${ADDRESS} `);
	await press("Email me a code");
	await screen.findByLabelText("Code");
}
async function typeCode() {
	type("Code", "1234 5678");
	await press("Confirm");
}
const reload = () => {
	cleanup();
	reopen();
};

describe("a right code", () => {
	it("stays signed in here for who ticked that, over a reload, and asks it for no other", async () => {
		const STAY = "/api/account/stay-signed-in";
		const longer = `h.${btoa(JSON.stringify({ sub: "ann", exp: EXP + 9999, stay: true }))}.s`;
		answers[STAY] = [{ body: { token: longer } }];
		reopen();
		const box = () => screen.findByLabelText("Stay signed in on this device");
		expect(await box()).not.toBeChecked();
		fireEvent.click(await box());
		await askForCode();
		reload();
		await typeCode();
		await vi.waitFor(() => expect(getSessionToken()).toBe(longer));
		expect(posted(STAY)).toEqual([{ stay: true }]);

		// Whoever is next at this browser.
		clearSessionToken();
		reload();
		expect(await box()).not.toBeChecked();
		await askForCode();
		await typeCode();
		await vi.waitFor(() => expect(getSessionToken()).toBe(TOKEN));
		expect(posted(STAY)).toHaveLength(1);
	});

	it("signs in, over a reload, and leads to what they came for", async () => {
		rememberReturnTo("/projects/p1");
		reopen();
		await askForCode();
		reload();
		expect(screen.getByText(ADDRESS)).toBeVisible();
		await typeCode();
		await vi.waitFor(() => expect(navigate).toHaveBeenCalled());
		expect(navigate.mock.calls).toEqual([["/projects/p1", { replace: true }]]);
		expect(posted("/api/auth/email/start")).toEqual([{ address: ADDRESS }]);
		expect(posted(VERIFY)).toEqual([{ ticket: "t1", code: "1234 5678" }]);
		expect(getSessionToken()).toBe(TOKEN);
		expect(emailSignInWaiting()).toBeNull();
	});

	it("leads to the app's code where the account has one, which a reload keeps", async () => {
		answers[VERIFY] = [answer({ second_factor: { ticket: "s1", goes_now: false } })];
		reopen();
		await askForCode();
		await typeCode();
		await screen.findByText("One more step");
		expect(getSessionToken()).toBeNull();
		reload();
		type("Code from your app", "123456");
		await press("Sign in");
		await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/app", { replace: true }));
		expect(posted("/api/auth/second-factor")).toEqual([{ ticket: "s1", code: "123456" }]);
	});

	it("asks an address on no account what they want, and makes one on a press", async () => {
		answers[VERIFY] = [answer(NEW)];
		reopen();
		await askForCode();
		await typeCode();
		expect(await screen.findByRole("heading")).toHaveTextContent("doesn't open an account yet");
		expect(posted("/api/auth/email/create")).toEqual([]);
		reload();
		await press("Create an account");
		expect(await screen.findByText(/that mailbox, nobody can let you back in/)).toBeVisible();
		expect(posted("/api/auth/email/create")).toEqual([{ ticket: "t1" }]);
		await press("Not now");
		expect(navigate).toHaveBeenCalledWith("/app", { replace: true });
		expect(localStorage.getItem("beats:addresses-told:v1:ann:own")).toBe(JSON.stringify([AT]));
	});

	it("says first that an account was made with the address", async () => {
		answers[VERIFY] = [answer({ first_time: { closed: null, unconfirmed: true } })];
		reopen();
		await askForCode();
		await typeCode();
		expect(await screen.findByText(/address was never confirmed/)).toBeVisible();
		expect(button("Make a new account")).not.toBeNull();
		await press("Sign in to it");
		expect(screen.getByRole("heading")).toHaveTextContent("Sign in to the account you have");
	});

	it("takes nobody for the owner of an account that another tab signed in to", async () => {
		answers[VERIFY] = [answer(NEW)];
		reopen();
		await askForCode();
		localStorage.setItem("beats_session_token", TOKEN);
		await typeCode();
		await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/app", { replace: true }));
		expect(info).toHaveBeenCalledWith(
			expect.stringContaining("signed in already"),
			expect.anything(),
		);
		expect(firstSignInWaiting()).toBeNull();
	});
});

it("gives the form's heading the focus on the way back, for whoever hears the page", async () => {
	reopen();
	await askForCode();
	await press("Sign in another way");
	expect(screen.getByRole("heading")).toHaveFocus();
});

it("leads back to signing in, though they came to make an account", async () => {
	answers[VERIFY] = [refusal(409, "ADDRESS_NO_SIGN_IN", "Sign in the way you usually do.")];
	reopen("/sign-in?new");
	await press("Sign in");
	await askForCode();
	await typeCode();
	expect(await screen.findByText("Sign in the way you usually do.")).toBeVisible();
	expect(button("Continue with a passkey")).not.toBeNull();
});

describe("the account they have", () => {
	it("is opened by the address from then on, once they signed in and said so", async () => {
		answers[VERIFY] = [answer(NEW)];
		reopen();
		await askForCode();
		await typeCode();
		await press("I already have one");
		await press("Continue with a passkey");
		expect(await screen.findByText("ana@work.test")).toBeVisible();
		expect(screen.getByText(ADDRESS)).toBeVisible();
		expect(posted("/api/account/addresses/claim")).toEqual([]);
		await press("Let it sign me in");
		await vi.waitFor(() => expect(navigate).toHaveBeenCalled());
		expect(posted("/api/account/addresses/claim")).toEqual([{ ticket: "t1" }]);
		expect(success).toHaveBeenCalledWith(`${ADDRESS} signs you in now`);
		expect(localStorage.getItem("beats:addresses-told:v1:ann:own")).toBe(JSON.stringify([AT]));
	});

	it("is not found by another address that is on none, and what they claim is kept", async () => {
		answers[VERIFY] = [answer(NEW)];
		keepFirstSignIn({
			ticket: "g1",
			provider: "google",
			provider_name: "Google",
			name: null,
			email: "ana@gmail.com",
			email_verified: true,
			managed: false,
			address: "kept",
			closed: null,
			claiming: true,
			askedAt: Date.now(),
		});
		reopen();
		await askForCode();
		await typeCode();
		expect(await screen.findByRole("alert")).toHaveTextContent(
			`No account signs in with ${ADDRESS}`,
		);
		expect(firstSignInWaiting()).toMatchObject({ ticket: "g1", claiming: true });
		expect(button("Continue with a passkey")).not.toBeNull();
	});
});

it("stays for a wrong code and a lost answer, and leaves for an address that opens nothing", async () => {
	answers[VERIFY] = [
		refusal(400, "CODE_WRONG", "That isn't the code."),
		"lost",
		refusal(409, "ADDRESS_NO_SIGN_IN", "It doesn't sign you in."),
	];
	reopen();
	await askForCode();
	await typeCode();
	expect(await screen.findByRole("alert")).toHaveTextContent("That isn't the code.");
	await typeCode();
	expect(await screen.findByRole("alert")).toHaveTextContent("The answer got lost.");
	await typeCode();
	expect(await screen.findByRole("button", { name: "Email me a code" })).toBeVisible();
	expect(screen.getByRole("alert")).toHaveTextContent("It doesn't sign you in.");
	expect(emailSignInWaiting()).toBeNull();
});

describe("the box for the address", () => {
	it("is there in a browser that has no passkeys", async () => {
		passkeys.here = false;
		reopen();
		await askForCode();
	});

	it.each([
		["an API from before it", { status: 404, body: { detail: "Not Found" } }],
		["a deployment that has it closed", { body: { offered: false } }],
	])("is not there with %s", async (_, door) => {
		answers["/api/auth/email"] = [door];
		reopen();
		await screen.findByRole("button", { name: "Continue with Google" });
		expect(button("Email me a code")).toBeNull();
		expect(screen.queryByText(/couldn't be loaded/)).toBeNull();
	});

	it("is said to be missing where nothing tells, beside what is known", async () => {
		answers["/api/auth/email"] = ["lost", { body: { offered: true } }];
		reopen();
		await screen.findByText(/couldn't be loaded/);
		expect(button("Continue with Google")).not.toBeNull();
		await press("Try again");
		expect(await screen.findByRole("button", { name: "Email me a code" })).toBeVisible();
	});
});
