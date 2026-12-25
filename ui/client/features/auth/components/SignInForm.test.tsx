/**
 * Tests for SignInForm — signing in, and signing up with a passkey.
 *
 * Pin the contract that matters: mode switching, the
 * NotAllowedError-as-cancellation friendly-copy carve-out, and the
 * unsupported-browser fallback. Skips the actual WebAuthn ceremony —
 * we mock @simplewebauthn/browser because exercising it would require a
 * synthetic authenticator and isn't what these tests are about.
 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@simplewebauthn/browser", () => ({
	browserSupportsWebAuthn: vi.fn(() => true),
	startRegistration: vi.fn(),
	startAuthentication: vi.fn(),
}));

vi.mock("../api/authApi", () => ({
	registerStart: vi.fn(),
	confirmSignUp: vi.fn(),
	forgetPasskey: vi.fn(),
	signUpOptions: vi.fn(),
	verifyRegistration: vi.fn(),
	getLoginOptions: vi.fn(),
	verifyLogin: vi.fn(),
	getCurrentUser: vi.fn(() => Promise.resolve({ email: "test@example.com", display_name: "Test" })),
	// No providers by default, matching a deployment without single sign-on —
	// every test outside the SSO block asserts the single-door UI.
	getSsoProviders: vi.fn(() => Promise.resolve([])),
	getEmailDoor: vi.fn(() => Promise.resolve(false)),
	startSsoSignIn: vi.fn(),
	listCredentials: vi.fn(() => Promise.resolve([])),
}));

vi.mock("../stores/authStore", () => ({
	setSessionToken: vi.fn(),
	setUser: vi.fn(),
}));

import {
	browserSupportsWebAuthn,
	startAuthentication,
	startRegistration,
} from "@simplewebauthn/browser";
import { ApiError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import {
	confirmSignUp,
	forgetPasskey,
	getLoginOptions,
	getSsoProviders,
	listCredentials,
	registerStart,
	signUpOptions,
	startSsoSignIn,
	verifyLogin,
	verifyRegistration,
} from "../api/authApi";
import { setSessionToken, setUser } from "../stores/authStore";
import { SignInForm as Form } from "./SignInForm";

const SignInForm = (props: Partial<ComponentProps<typeof Form>>) => (
	<Form onCode={() => {}} {...props} />
);

function renderForm(props: ComponentProps<typeof SignInForm> = {}) {
	return render(<SignInForm {...props} />);
}

afterEach(() => {
	cleanup();
	sessionStorage.clear();
	vi.clearAllMocks();
	(browserSupportsWebAuthn as ReturnType<typeof vi.fn>).mockReturnValue(true);
});

describe("SignInForm", () => {
	describe("where it opens", () => {
		it("renders the login mode by default", () => {
			renderForm();
			expect(screen.getByRole("heading", { name: `Sign in to ${APP_NAME}` })).toBeInTheDocument();
			expect(screen.getByRole("button", { name: "Continue with a passkey" })).toBeInTheDocument();
		});

		it("renders the register-email mode when initialMode is register-email", () => {
			renderForm({ initialMode: "register-email" });
			expect(screen.getByText("Create your account")).toBeInTheDocument();
			expect(screen.getByLabelText(/Email/i)).toBeInTheDocument();
		});
	});

	describe("browser support fallback", () => {
		it("shows the unsupported-browser copy when WebAuthn is unavailable", () => {
			(browserSupportsWebAuthn as ReturnType<typeof vi.fn>).mockReturnValue(false);
			renderForm();
			expect(screen.getByText(/This browser can't use passkeys/)).toBeInTheDocument();
			// And the auth UI is hidden — no sign-in button rendered.
			expect(
				screen.queryByRole("button", { name: "Continue with a passkey" }),
			).not.toBeInTheDocument();
		});

		it("blames the address and not the browser on a plain http page", () => {
			(browserSupportsWebAuthn as ReturnType<typeof vi.fn>).mockReturnValue(false);
			vi.stubGlobal("isSecureContext", false);
			renderForm();
			vi.unstubAllGlobals();
			expect(screen.getByText(/Passkeys need a secure address: https/)).toBeInTheDocument();
			expect(screen.queryByText(/This browser can't use passkeys/)).not.toBeInTheDocument();
		});

		it("offers the providers there are, and no passkey", async () => {
			(browserSupportsWebAuthn as ReturnType<typeof vi.fn>).mockReturnValue(false);
			(getSsoProviders as ReturnType<typeof vi.fn>).mockResolvedValueOnce([
				{ id: "work", name: "Work" },
			]);
			renderForm({ initialMode: "register-email" });
			await userEvent.click(await screen.findByRole("button", { name: "Continue with Work" }));
			expect(startSsoSignIn).toHaveBeenCalledWith("work");
			expect(screen.getByText(/This browser can't use passkeys/)).toBeInTheDocument();
			expect(screen.queryByLabelText("Email")).not.toBeInTheDocument();
			expect(screen.queryByRole("button", { name: /passkey|an account/i })).not.toBeInTheDocument();
		});
	});

	describe("mode switching", () => {
		it("switches from login to register-email via the bottom link", async () => {
			renderForm();
			const switchBtn = screen.getByRole("button", { name: /Create an account/i });
			await userEvent.click(switchBtn);
			expect(screen.getByText("Create your account")).toBeInTheDocument();
		});

		it("switches back to login from register-email", async () => {
			renderForm({ initialMode: "register-email" });
			const switchBtn = screen.getByRole("button", { name: "Sign in" });
			await userEvent.click(switchBtn);
			expect(screen.getByRole("heading", { name: `Sign in to ${APP_NAME}` })).toBeInTheDocument();
		});
	});

	describe("login flow", () => {
		it("signs in with what verifyLogin answers", async () => {
			(getLoginOptions as ReturnType<typeof vi.fn>).mockResolvedValue({
				options: { challenge: "x" },
			});
			(startAuthentication as ReturnType<typeof vi.fn>).mockResolvedValue({ id: "cred-1" });
			(verifyLogin as ReturnType<typeof vi.fn>).mockResolvedValue({
				verified: true,
				token: "jwt-abc",
			});

			renderForm();
			await userEvent.click(screen.getByRole("button", { name: "Continue with a passkey" }));

			// Wait for the side effects to settle.
			await vi.waitFor(() => {
				expect(setSessionToken).toHaveBeenCalledWith("jwt-abc");
			});
		});

		it("shows the cancellation copy on a NotAllowedError (user cancelled)", async () => {
			(getLoginOptions as ReturnType<typeof vi.fn>).mockResolvedValue({
				options: { challenge: "x" },
			});
			const cancelErr = new Error("aborted");
			cancelErr.name = "NotAllowedError";
			(startAuthentication as ReturnType<typeof vi.fn>).mockRejectedValue(cancelErr);

			renderForm();
			await userEvent.click(screen.getByRole("button", { name: "Continue with a passkey" }));

			expect(await screen.findByText(/No passkey was used/)).toBeInTheDocument();
			// The friendly copy must NOT include the raw error message.
			expect(screen.queryByText(/aborted/i)).not.toBeInTheDocument();
			expect(setSessionToken).not.toHaveBeenCalled();
		});

		it("shows the verified=false copy when the server rejects the credential", async () => {
			(getLoginOptions as ReturnType<typeof vi.fn>).mockResolvedValue({
				options: { challenge: "x" },
			});
			(startAuthentication as ReturnType<typeof vi.fn>).mockResolvedValue({ id: "cred-1" });
			(verifyLogin as ReturnType<typeof vi.fn>).mockResolvedValue({
				verified: false,
				token: "",
			});

			renderForm();
			await userEvent.click(screen.getByRole("button", { name: "Continue with a passkey" }));

			expect(
				await screen.findByText("Authentication failed. Please try again."),
			).toBeInTheDocument();
			expect(setSessionToken).not.toHaveBeenCalled();
		});
	});

	describe("registration flow", () => {
		it("submitting the email form advances to the passkey step", async () => {
			(registerStart as ReturnType<typeof vi.fn>).mockResolvedValue({
				options: { challenge: "y" },
				user_id: "u1",
			});

			renderForm({ initialMode: "register-email" });
			await userEvent.type(screen.getByLabelText(/Email/i), "new@example.com");
			await userEvent.click(screen.getByRole("button", { name: "Continue" }));

			expect(await screen.findByText("Set up your passkey")).toBeInTheDocument();
			expect(registerStart).toHaveBeenCalledWith("new@example.com", undefined);
		});

		it("forwards an optional display name when provided", async () => {
			(registerStart as ReturnType<typeof vi.fn>).mockResolvedValue({
				options: { challenge: "y" },
				user_id: "u1",
			});

			renderForm({ initialMode: "register-email" });
			await userEvent.type(screen.getByLabelText(/Email/i), "ada@example.com");
			await userEvent.type(screen.getByLabelText(/Display name/i), "Ada");
			await userEvent.click(screen.getByRole("button", { name: "Continue" }));

			await vi.waitFor(() => {
				expect(registerStart).toHaveBeenCalledWith("ada@example.com", "Ada");
			});
		});

		it("signs in with what a verified registration answers", async () => {
			(registerStart as ReturnType<typeof vi.fn>).mockResolvedValue({
				options: { challenge: "y" },
				user_id: "u1",
			});
			(startRegistration as ReturnType<typeof vi.fn>).mockResolvedValue({ id: "cred-2" });
			(verifyRegistration as ReturnType<typeof vi.fn>).mockResolvedValue({
				verified: true,
				token: "jwt-new",
			});

			renderForm({ initialMode: "register-email" });
			await userEvent.type(screen.getByLabelText(/Email/i), "new@example.com");
			await userEvent.click(screen.getByRole("button", { name: "Continue" }));

			// Now in passkey step; click Set Up Passkey.
			const setUpBtn = await screen.findByRole("button", { name: "Set up a passkey" });
			await userEvent.click(setUpBtn);

			await vi.waitFor(() => {
				expect(setSessionToken).toHaveBeenCalledWith("jwt-new");
			});
		});

		it("remembers the passkey an account is made with, before it signs in", async () => {
			// Signing in leaves the page, so it has to be kept by then, with
			// nobody signed in yet to say whose it is.
			const token = `h.${btoa(JSON.stringify({ sub: "ann" }))}.s`;
			vi.mocked(registerStart).mockResolvedValue({ options: {} as never, user_id: "ann" });
			vi.mocked(startRegistration).mockResolvedValue({ id: "cred-2" } as never);
			vi.mocked(verifyRegistration).mockResolvedValue({ verified: true, token });
			const at = "2026-12-15T15:56:21.410903";
			vi.mocked(listCredentials).mockResolvedValue([
				{ id: "cred-2", device_name: "Mac", created_at: at },
			]);
			let kept: string[] = [];
			vi.mocked(setSessionToken).mockImplementationOnce(() => {
				kept = JSON.parse(localStorage.getItem("beats:passkeys-told:v1:ann:own") ?? "[]");
			});

			renderForm({ initialMode: "register-email" });
			await userEvent.type(screen.getByLabelText(/Email/i), "new@example.com");
			await userEvent.click(screen.getByRole("button", { name: "Continue" }));
			await userEvent.click(await screen.findByRole("button", { name: "Set up a passkey" }));

			await vi.waitFor(() => expect(setSessionToken).toHaveBeenCalledWith(token));
			expect(listCredentials).toHaveBeenCalledWith(token);
			expect(kept).toEqual([at]);
		});

		it("registration NotAllowedError shows the friendly cancellation copy", async () => {
			(registerStart as ReturnType<typeof vi.fn>).mockResolvedValue({
				options: { challenge: "y" },
				user_id: "u1",
			});
			const cancelErr = new Error("aborted");
			cancelErr.name = "NotAllowedError";
			(startRegistration as ReturnType<typeof vi.fn>).mockRejectedValue(cancelErr);

			renderForm({ initialMode: "register-email" });
			await userEvent.type(screen.getByLabelText(/Email/i), "new@example.com");
			await userEvent.click(screen.getByRole("button", { name: "Continue" }));

			const setUpBtn = await screen.findByRole("button", { name: "Set up a passkey" });
			await userEvent.click(setUpBtn);

			expect(
				await screen.findByText("Registration was cancelled or timed out."),
			).toBeInTheDocument();
		});

		async function failToVerify(reason: Error) {
			vi.mocked(registerStart).mockResolvedValue({ options: {} as never, user_id: "u1" });
			vi.mocked(startRegistration).mockResolvedValue({ id: "cred-2" } as never);
			vi.mocked(verifyRegistration).mockRejectedValue(reason);
			renderForm({ initialMode: "register-email" });
			await userEvent.type(screen.getByLabelText(/Email/i), "new@example.com");
			await userEvent.click(screen.getByRole("button", { name: "Continue" }));
			await userEvent.click(await screen.findByRole("button", { name: "Set up a passkey" }));
		}

		it("asks to sign in when the answer is lost, and makes no second passkey", async () => {
			// It would replace the first on the device, and the API may have kept that.
			await failToVerify(new TypeError("Failed to fetch"));
			expect(await screen.findByText(/may be there already/)).toBeInTheDocument();
			expect(screen.getByRole("button", { name: "Continue with a passkey" })).toBeInTheDocument();
			expect(screen.queryByRole("button", { name: "Set up a passkey" })).toBeNull();
			expect(forgetPasskey).not.toHaveBeenCalled();
		});

		it("starts over when the API refuses, and has the device forget the passkey", async () => {
			await failToVerify(new ApiError(409, "Email already registered"));
			expect(forgetPasskey).toHaveBeenCalledWith({}, "cred-2");
			expect(await screen.findByText("Email already registered")).toBeInTheDocument();
			expect(screen.getByRole("button", { name: "Continue" })).toBeInTheDocument();
		});

		it("signs in though the passkey list never answers", async () => {
			vi.mocked(registerStart).mockResolvedValue({ options: {} as never, user_id: "u1" });
			vi.mocked(startRegistration).mockResolvedValue({ id: "cred-2" } as never);
			vi.mocked(verifyRegistration).mockResolvedValue({ verified: true, token: "jwt-new" });
			vi.mocked(listCredentials).mockReturnValueOnce(new Promise(() => {}));
			renderForm({ initialMode: "register-email" });
			await userEvent.type(screen.getByLabelText(/Email/i), "new@example.com");
			await userEvent.click(screen.getByRole("button", { name: "Continue" }));
			const setUp = await screen.findByRole("button", { name: "Set up a passkey" });
			vi.useFakeTimers();
			try {
				fireEvent.click(setUp);
				await vi.advanceTimersByTimeAsync(3000);
				expect(setSessionToken).toHaveBeenCalledWith("jwt-new");
			} finally {
				vi.useRealTimers();
			}
		});

		it("the email Continue button is disabled until an email is typed", () => {
			renderForm({ initialMode: "register-email" });
			const btn = screen.getByRole("button", { name: "Continue" });
			expect(btn).toBeDisabled();
		});
	});

	describe("who it is", () => {
		it("setUser is invoked after a successful login (best-effort, no await)", async () => {
			(getLoginOptions as ReturnType<typeof vi.fn>).mockResolvedValue({
				options: { challenge: "x" },
			});
			(startAuthentication as ReturnType<typeof vi.fn>).mockResolvedValue({ id: "cred-1" });
			(verifyLogin as ReturnType<typeof vi.fn>).mockResolvedValue({
				verified: true,
				token: "jwt-abc",
			});

			renderForm();
			await userEvent.click(screen.getByRole("button", { name: "Continue with a passkey" }));

			await vi.waitFor(() => {
				// setUser is called from the .then() of getCurrentUser, which is
				// fire-and-forget — the user lands on /app even if it's slow.
				expect(setUser).toHaveBeenCalledWith({
					email: "test@example.com",
					displayName: "Test",
				});
			});
		});
	});

	describe("a sign-up whose address is confirmed by a code", () => {
		const sent = (ticket: string) => ({ ticket, resend_in_seconds: 60 });
		const options = { options: {} as never, user_id: "u1" };

		async function untilCode() {
			vi.mocked(registerStart).mockResolvedValueOnce(sent("t1"));
			const utils = renderForm({ initialMode: "register-email" });
			await userEvent.type(screen.getByLabelText("Email"), "new@example.com");
			await userEvent.click(screen.getByRole("button", { name: "Continue" }));
			await screen.findByLabelText("Code");
			return utils;
		}

		async function confirm(code = "4821 9035") {
			await userEvent.type(screen.getByLabelText("Code"), code);
			await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
		}

		async function untilPasskey() {
			vi.mocked(confirmSignUp).mockResolvedValueOnce({ confirmed: true });
			const utils = await untilCode();
			await confirm();
			await screen.findByRole("button", { name: "Set up a passkey" });
			return utils;
		}

		it("asks for the code before the passkey", async () => {
			await untilPasskey();
			expect(confirmSignUp).toHaveBeenCalledWith("t1", "4821 9035");
		});

		it("says a code is wrong, and takes another", async () => {
			await untilCode();
			vi.mocked(confirmSignUp).mockRejectedValueOnce(
				new ApiError(400, "That code is wrong.", "CODE_WRONG"),
			);
			await confirm("1111 1111");
			expect(await screen.findByRole("alert")).toHaveTextContent("That code is wrong.");
			expect(screen.getByLabelText("Code")).toBeInTheDocument();
			// It says nothing of signing in.
			await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
			expect(screen.queryByRole("alert")).toBeNull();
		});

		it("goes to signing in when the address is somebody's already", async () => {
			await untilCode();
			vi.mocked(confirmSignUp).mockRejectedValueOnce(
				new ApiError(409, "There is an account with this address.", "ADDRESS_ON_ACCOUNT"),
			);
			await confirm();
			expect(await screen.findByRole("button", { name: "Continue with a passkey" })).toBeVisible();
			expect(screen.getByRole("alert")).toHaveTextContent("There is an account with this address.");
		});

		it("uses the newest code's ticket once another was sent", async () => {
			await untilCode();
			expect(screen.getByRole("button", { name: /Send another in/ })).toBeDisabled();
			// The minute is over for a page that was reloaded after it.
			const kept = JSON.parse(sessionStorage.getItem("beats.sign-up") ?? "");
			sessionStorage.setItem("beats.sign-up", JSON.stringify({ ...kept, resendAt: 0 }));
			cleanup();
			renderForm({ initialMode: "register-email" });

			vi.mocked(registerStart).mockResolvedValueOnce(sent("t2"));
			await userEvent.type(screen.getByLabelText("Code"), "1111 1111");
			await userEvent.click(screen.getByRole("button", { name: "Send another" }));
			expect(registerStart).toHaveBeenLastCalledWith("new@example.com", undefined);
			await screen.findByRole("button", { name: /Send another in/ });
			vi.mocked(confirmSignUp).mockResolvedValueOnce({ confirmed: true });
			await confirm();
			expect(confirmSignUp).toHaveBeenCalledWith("t2", "4821 9035");
		});

		it("goes on after a reload, at the code and at the passkey", async () => {
			await untilCode();
			cleanup();
			renderForm({ initialMode: "register-email" });
			expect(screen.getByText("new@example.com")).toBeInTheDocument();

			vi.mocked(confirmSignUp).mockResolvedValueOnce({ confirmed: true });
			await confirm();
			await screen.findByRole("button", { name: "Set up a passkey" });
			cleanup();
			renderForm({ initialMode: "register-email" });
			vi.mocked(signUpOptions).mockResolvedValueOnce(options);
			vi.mocked(startRegistration).mockResolvedValueOnce({ id: "cred-2" } as never);
			vi.mocked(verifyRegistration).mockResolvedValueOnce({ verified: true, token: "jwt-new" });
			await userEvent.click(screen.getByRole("button", { name: "Set up a passkey" }));
			await vi.waitFor(() => expect(setSessionToken).toHaveBeenCalledWith("jwt-new"));
			expect(signUpOptions).toHaveBeenCalledWith("t1");
			expect(sessionStorage.getItem("beats.sign-up")).toBeNull();
		});

		it.each([
			["is refused", new ApiError(400, "Too late"), /Too late/],
			["gets no answer", new TypeError("Failed to fetch"), /got lost. Try again/],
		])("stays for another passkey when one %s, with new options", async (_, reason, said) => {
			const [first, second] = [{ challenge: "1" }, { challenge: "2" }] as never[];
			await untilPasskey();
			vi.mocked(signUpOptions)
				.mockResolvedValueOnce({ options: first as never, user_id: "u1" })
				.mockResolvedValueOnce({ options: second as never, user_id: "u1" });
			vi.mocked(startRegistration).mockResolvedValue({ id: "cred-2" } as never);
			vi.mocked(verifyRegistration)
				.mockRejectedValueOnce(reason)
				.mockResolvedValueOnce({ verified: true, token: "jwt-new" });
			await userEvent.click(screen.getByRole("button", { name: "Set up a passkey" }));
			expect(await screen.findByText(said)).toBeInTheDocument();
			await userEvent.click(screen.getByRole("button", { name: "Set up a passkey" }));
			await vi.waitFor(() => expect(setSessionToken).toHaveBeenCalledWith("jwt-new"));
			expect(startRegistration).toHaveBeenLastCalledWith({ optionsJSON: second });
		});

		it("says that a code whose ticket was lost won't work", async () => {
			await untilCode();
			const kept = JSON.parse(sessionStorage.getItem("beats.sign-up") ?? "");
			sessionStorage.setItem("beats.sign-up", JSON.stringify({ ...kept, resendAt: 0 }));
			cleanup();
			renderForm({ initialMode: "register-email" });
			vi.mocked(registerStart).mockRejectedValueOnce(new TypeError("Failed to fetch"));
			await userEvent.click(screen.getByRole("button", { name: "Send another" }));
			expect(await screen.findByRole("alert")).toHaveTextContent("it won't work here");
		});

		it("goes on when they come back to it through signing in", async () => {
			await untilCode();
			cleanup();
			renderForm({ initialMode: "login" });
			await userEvent.click(screen.getByRole("button", { name: "Create an account" }));
			expect(screen.getByLabelText("Code")).toBeInTheDocument();
			expect(screen.getByText("new@example.com")).toBeInTheDocument();
		});

		it("makes no passkey once another tab finished, which would replace that one's", async () => {
			await untilPasskey();
			vi.mocked(signUpOptions).mockRejectedValueOnce(
				new ApiError(409, "Your account is there already.", "SIGN_UP_DONE"),
			);
			await userEvent.click(screen.getByRole("button", { name: "Set up a passkey" }));
			expect(await screen.findByRole("button", { name: "Continue with a passkey" })).toBeVisible();
			expect(screen.getByRole("alert")).toHaveTextContent("Your account is there already.");
			expect(startRegistration).not.toHaveBeenCalled();
		});

		it("is over once they sign in to another account", async () => {
			await untilCode();
			cleanup();
			vi.mocked(getLoginOptions).mockResolvedValue({ options: {} as never });
			vi.mocked(startAuthentication).mockResolvedValue({ id: "cred-1" } as never);
			vi.mocked(verifyLogin).mockResolvedValue({ verified: true, token: "jwt-abc" });
			renderForm();
			await userEvent.click(screen.getByRole("button", { name: "Continue with a passkey" }));
			await vi.waitFor(() => expect(setSessionToken).toHaveBeenCalledWith("jwt-abc"));
			expect(sessionStorage.getItem("beats.sign-up")).toBeNull();
		});
	});

	describe("single sign-on — the second door", () => {
		const providers = [
			{ id: "google", name: "Google" },
			{ id: "work", name: "Work" },
		];

		it("shows no provider buttons when none is set up", async () => {
			renderForm({ initialMode: "login" });
			// Wait for the fetch to settle, so this can't pass merely by being early.
			await vi.waitFor(() => expect(getSsoProviders).toHaveBeenCalled());
			// The passkey's alone.
			expect(screen.getAllByRole("button", { name: /Continue with/i })).toHaveLength(1);
		});

		it("offers one button per provider, alongside the passkey login", async () => {
			vi.mocked(getSsoProviders).mockResolvedValue(providers);
			renderForm({ initialMode: "login" });

			expect(await screen.findByRole("button", { name: /Continue with Google/i })).toBeTruthy();
			expect(screen.getByRole("button", { name: /Continue with Work/i })).toBeTruthy();
			// Both doors stay open.
			expect(screen.getByRole("button", { name: "Continue with a passkey" })).toBeTruthy();
		});

		it("starts the sign-in with the provider that was clicked", async () => {
			vi.mocked(getSsoProviders).mockResolvedValue(providers);
			vi.mocked(startSsoSignIn).mockReturnValue(new Promise(() => {}));
			renderForm({ initialMode: "login" });

			await userEvent.click(await screen.findByRole("button", { name: /Continue with Work/i }));
			expect(startSsoSignIn).toHaveBeenCalledWith("work");
		});

		it("says when they can't be read, and tries again", async () => {
			// Somebody whose only way in is a provider would find no button, and no word.
			vi.mocked(getSsoProviders).mockRejectedValueOnce(new TypeError("Failed to fetch"));
			renderForm();
			expect(await screen.findByText(/couldn't be loaded/)).toBeTruthy();
			vi.mocked(getSsoProviders).mockResolvedValueOnce(providers);
			await userEvent.click(screen.getByRole("button", { name: "Try again" }));
			expect(await screen.findByRole("button", { name: "Continue with Google" })).toBeTruthy();
		});

		it("can be used again in a page the browser brought back as it was left", async () => {
			vi.mocked(getSsoProviders).mockResolvedValue(providers);
			vi.mocked(startSsoSignIn).mockResolvedValue(undefined);
			renderForm();
			const button = await screen.findByRole("button", { name: "Continue with Google" });
			await userEvent.click(button);
			expect(button).toBeDisabled();
			fireEvent(window, new PageTransitionEvent("pageshow", { persisted: true }));
			expect(button).toBeEnabled();
		});

		it("says so when the provider can't be reached, and lets you try again", async () => {
			vi.mocked(getSsoProviders).mockResolvedValue(providers);
			vi.mocked(startSsoSignIn).mockRejectedValue(new Error("Google can't be reached right now."));
			renderForm({ initialMode: "login" });

			const button = await screen.findByRole("button", { name: /Continue with Google/i });
			await userEvent.click(button);
			expect(await screen.findByText(/can't be reached/i)).toBeTruthy();
			expect((button as HTMLButtonElement).disabled).toBe(false);
		});
	});
});
