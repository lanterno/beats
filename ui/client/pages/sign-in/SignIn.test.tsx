/** Where the page leads once somebody is signed in, and what it opens on. */
import { cleanup, render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const navigate = vi.fn();
vi.mock("react-router", async () => ({
	...(await vi.importActual<typeof import("react-router")>("react-router")),
	useNavigate: () => navigate,
}));

let isAuthenticated = false;
vi.mock("@/features/auth", async () => ({
	...(await vi.importActual<typeof import("@/features/auth")>("@/features/auth")),
	useAuth: () => ({ isAuthenticated, isLoading: false }),
}));

vi.mock("@simplewebauthn/browser", () => ({ browserSupportsWebAuthn: () => true }));

import { rememberReturnTo } from "@/shared/lib";
import SignIn from "./SignIn";

const open = (address: string) =>
	render(
		<StrictMode>
			<MemoryRouter initialEntries={[address]}>
				<SignIn />
			</MemoryRouter>
		</StrictMode>,
	);

beforeEach(() => {
	isAuthenticated = false;
	sessionStorage.clear();
	vi.stubGlobal(
		"fetch",
		vi.fn(async () => new Response(JSON.stringify({ providers: [] }))),
	);
});
afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
	navigate.mockReset();
});

describe("the sign-in page", () => {
	it("leads to the page they came for, once", () => {
		rememberReturnTo("/organisations/join/t1");
		isAuthenticated = true;
		open("/sign-in");
		expect(navigate.mock.calls).toEqual([["/organisations/join/t1", { replace: true }]]);
	});

	it("says that an invitation waits, and opens on making an account for it", () => {
		rememberReturnTo("/organisations/join#t1");
		open("/sign-in");
		expect(screen.getByText(/You have an invitation to an organisation/)).toBeVisible();
		expect(screen.getByLabelText("Email")).toBeVisible();
	});

	it("opens on making an account where a link says so, or one was begun in this tab", () => {
		open("/sign-in");
		expect(screen.getByRole("button", { name: "Continue with a passkey" })).toBeVisible();
		cleanup();
		open("/sign-in?new");
		expect(screen.getByLabelText("Email")).toBeVisible();
		cleanup();
		const waiting = { ticket: "t", email: "ana@example.com", displayName: "", confirmed: false };
		const at = { askedAt: Date.now(), resendAt: 0 };
		sessionStorage.setItem("beats.sign-up", JSON.stringify({ ...waiting, ...at }));
		open("/sign-in");
		expect(screen.getByLabelText("Code")).toBeVisible();
		expect(screen.getByText("ana@example.com")).toBeVisible();
	});
});
