/**
 * The page an assistant sends the person to. What is pinned is what could let
 * one in that the person did not mean to, or to more than they chose: nothing is
 * sent without the click, once for two, with the address as it came; a refusal
 * stays here; and an answer already given is not offered again.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { get, post, startSsoConfirm, reauthenticate } = vi.hoisted(() => ({
	get: vi.fn(),
	post: vi.fn(),
	startSsoConfirm: vi.fn(),
	reauthenticate: vi.fn(),
}));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, post };
});
vi.mock("@/features/auth/api/authApi", async () => {
	const actual = await vi.importActual<typeof import("@/features/auth/api/authApi")>(
		"@/features/auth/api/authApi",
	);
	return { ...actual, startSsoConfirm, reauthenticate };
});

import { ApiError } from "@/shared/api";
import { provideSession } from "@/shared/session";
import ConnectAssistantPage from "./ConnectAssistantPage";

const CHECK = "/api/oauth/authorization/check";
const APPROVE = "/api/oauth/authorization/approve";
const DECLINE = "/api/oauth/authorization/decline";
// A parameter twice and a raw plus: what the API has to be handed untouched.
const QUERY = "?client_id=https%3A%2F%2Fclaude.ai%2Fc&state=a+b%2Bc&state=d&code=x&error=y";
const BACK = "https://claude.ai/api/mcp/auth_callback?code=lpc_1&state=a+b%2Bc&iss=x";

const checked = (over: object = {}) => ({
	client_name: "Claude",
	client_domain: "claude.ai",
	redirect_host: "claude.ai",
	redirect_is_local: false,
	scopes: ["read", "write:timer", "write:notes", "write:time"],
	redirect_to: null,
	error: null,
	...over,
});

const realLocation = window.location;
const replace = vi.fn();
let inFront: boolean;
let check: () => object;
let approve: () => object;
let confirmsWith: "passkey" | "provider" | "address";

beforeEach(() => {
	vi.clearAllMocks();
	sessionStorage.clear();
	Object.defineProperty(window, "location", {
		configurable: true,
		value: { ...realLocation, replace },
	});
	inFront = true;
	vi.spyOn(document, "hasFocus").mockImplementation(() => inFront);
	check = () => checked();
	approve = () => ({ redirect_to: BACK });
	confirmsWith = "passkey";
	get.mockImplementation(async (path: string) =>
		path === "/api/account/me"
			? { ways_in: [{ kind: confirmsWith, id: "w1", provider_name: "Google", confirms: true }] }
			: [
					{ id: "a", name: "Acme", archived: false },
					{ id: "b", name: "Beta", archived: false },
				],
	);
	post.mockImplementation(async (path: string) => {
		if (path === CHECK) return check();
		if (path === APPROVE) return approve();
		if (path === "/api/account/reauth/email") return { ticket: "t1", resend_in_seconds: 60 };
		return { redirect_to: "https://claude.ai/api/mcp/auth_callback?error=access_denied" };
	});
});
afterEach(() => {
	cleanup();
	Object.defineProperty(window, "location", { configurable: true, value: realLocation });
});

function open(query = QUERY) {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	return render(
		<MemoryRouter initialEntries={[`/connect-assistant${query}`]}>
			<QueryClientProvider client={client}>
				<ConnectAssistantPage />
			</QueryClientProvider>
		</MemoryRouter>,
	);
}

/** The button, once the page has been in front for the moment it waits. */
const connect = async () => {
	const button = await screen.findByRole("button", { name: "Connect" });
	await waitFor(() => expect(button).toBeEnabled());
	return button;
};
const pill = (name: string) => screen.getByRole("button", { name });
const sentTo = (path: string) =>
	post.mock.calls.filter(([p]) => p === path).map(([, body]) => body);

describe("connecting", () => {
	it("hands the API the address as it came, and lets nobody in before the click", async () => {
		open();
		await connect();
		expect(sentTo(CHECK)).toEqual([{ query: QUERY }]);
		expect(sentTo(APPROVE)).toEqual([]);
	});

	it("sends once for two clicks, with every permission off, and goes where the API says", async () => {
		open();
		const button = await connect();
		fireEvent.click(button);
		fireEvent.click(button);

		await waitFor(() => expect(replace).toHaveBeenCalledWith(BACK));
		expect(sentTo(APPROVE)).toEqual([
			expect.objectContaining({
				query: QUERY,
				scopes: ["read"],
				project_ids: null,
				lifetime_days: 90,
			}),
		]);
		expect(replace).toHaveBeenCalledTimes(1);
	});

	it("takes no click that lands as the page comes to the front", async () => {
		// Opened behind another window, which closes on the first half of a double-click.
		inFront = false;
		open();
		const button = await screen.findByRole("button", { name: "Connect" });
		inFront = true;
		fireEvent.focus(window);
		fireEvent.click(button);
		expect(sentTo(APPROVE)).toEqual([]);

		fireEvent.click(await connect());
		await waitFor(() => expect(replace).toHaveBeenCalledWith(BACK));
		expect(sentTo(APPROVE)).toHaveLength(1);
	});

	it("offers only what it asked for", async () => {
		check = () => checked({ scopes: ["read", "write:notes", "write:unheard-of"] });
		open();
		await connect();
		expect(pill("Leave notes")).toHaveAttribute("aria-pressed", "false");
		expect(screen.queryByRole("button", { name: "Start and stop my timer" })).toBeNull();
		expect(screen.queryByRole("button", { name: "Ask to change my hours" })).toBeNull();
	});

	it("has them still when the person is back from confirming at their provider", async () => {
		confirmsWith = "provider";
		approve = () => {
			throw new ApiError(403, "Sign in again.", "REAUTH_REQUIRED");
		};
		const page = open();
		await connect();
		fireEvent.click(pill("Leave notes"));
		fireEvent.click(pill("30 days"));
		fireEvent.click(pill("Connect"));
		const dialog = within(await screen.findByRole("dialog"));
		fireEvent.click(dialog.getByRole("button", { name: "Use Google" }));
		await waitFor(() => expect(startSsoConfirm).toHaveBeenCalledWith("w1", undefined));

		page.unmount();
		approve = () => ({ redirect_to: BACK });
		open();
		fireEvent.click(await connect());
		await waitFor(() => expect(replace).toHaveBeenCalledWith(BACK));
		expect(sentTo(APPROVE)[1]).toMatchObject({
			scopes: ["read", "write:notes"],
			lifetime_days: 30,
		});
	});

	it("has them still after the second trip to the mail for a code", async () => {
		confirmsWith = "address";
		provideSession({
			getToken: () => `h.${btoa(JSON.stringify({ sub: "ann" }))}.s`,
			getUserKey: () => null,
			subscribe: () => () => {},
			clear: () => {},
			signOut: async () => {},
		});
		approve = () => {
			throw new ApiError(403, "Sign in again.", "REAUTH_REQUIRED");
		};
		let page = open();
		await connect();
		fireEvent.click(pill("Only some"));
		fireEvent.click(await screen.findByRole("checkbox", { name: "Beta" }));
		fireEvent.click(pill("Connect"));
		fireEvent.click(await screen.findByRole("button", { name: "Use a code to w1" }));
		await screen.findByLabelText("Code");

		page.unmount();
		page = open();
		// It opens on the code that waits, and they go to read it once more.
		fireEvent.click(await connect());
		await screen.findByLabelText("Code");

		page.unmount();
		approve = () => ({ redirect_to: BACK });
		open();
		fireEvent.click(await connect());
		await waitFor(() => expect(replace).toHaveBeenCalledWith(BACK));
		expect(sentTo(APPROVE)[2]).toMatchObject({ project_ids: ["b"] });
	});

	it("keeps the choices through a fresh sign-in", async () => {
		approve = () => {
			if (reauthenticate.mock.calls.length > 0) return { redirect_to: BACK };
			throw new ApiError(403, "Sign in again.", "REAUTH_REQUIRED");
		};
		open();
		await connect();
		fireEvent.click(pill("Only some"));
		fireEvent.click(await screen.findByRole("checkbox", { name: "Beta" }));
		fireEvent.click(pill("Leave notes"));
		fireEvent.click(pill("30 days"));
		fireEvent.click(pill("Connect"));
		const dialog = within(await screen.findByRole("dialog"));
		fireEvent.click(dialog.getByRole("button", { name: "Use my passkey" }));

		await waitFor(() => expect(replace).toHaveBeenCalledWith(BACK));
		expect(sentTo(APPROVE)[1]).toMatchObject({
			scopes: ["read", "write:notes"],
			project_ids: ["b"],
			lifetime_days: 30,
		});
	});

	it("says so when the answer is refused, and can be sent again", async () => {
		approve = () => {
			throw new ApiError(409, "An account holds at most 10.", "MCP_TOKEN_LIMIT");
		};
		open();
		fireEvent.click(await connect());
		expect(await screen.findByRole("alert")).toHaveTextContent("An account holds at most 10.");
		expect(pill("Connect")).toBeEnabled();
		expect(replace).not.toHaveBeenCalled();
	});

	it.each(["javascript:alert(1)", "http://claude.ai/callback", "data:text/html,x", "/settings"])(
		"never opens %s",
		async (address) => {
			approve = () => ({ redirect_to: address });
			open();
			fireEvent.click(await connect());
			expect(await screen.findByRole("alert")).toBeTruthy();
			expect(replace).not.toHaveBeenCalled();
		},
	);
});

describe("saying no", () => {
	it("sends the person back with it, and approves nothing", async () => {
		open();
		await connect();
		fireEvent.click(pill("Cancel"));
		await waitFor(() =>
			expect(replace).toHaveBeenCalledWith(expect.stringContaining("error=access_denied")),
		);
		expect(sentTo(DECLINE)).toEqual([{ query: QUERY }]);
		expect(sentTo(APPROVE)).toEqual([]);
	});
});

describe("a request answered already", () => {
	it("is not offered again in this tab, and the next one is", async () => {
		const { unmount } = open();
		fireEvent.click(await connect());
		await waitFor(() => expect(replace).toHaveBeenCalled());
		unmount();

		const again = open();
		expect(screen.getByRole("heading", { name: "Go back to the assistant" })).toBeTruthy();
		expect(screen.queryByRole("button", { name: "Connect" })).toBeNull();
		again.unmount();

		open("?client_id=https%3A%2F%2Fclaude.ai%2Fc&state=next");
		expect(await connect()).toBeTruthy();
	});
});

describe("a request that can't be answered", () => {
	it("stays here, in the API's words, when the address to answer is not the assistant's", async () => {
		check = () => {
			throw new ApiError(400, "It was stopped here.", "OAUTH_REDIRECT_REFUSED");
		};
		open();
		expect(await screen.findByRole("alert")).toHaveTextContent("It was stopped here.");
		expect(screen.getByRole("link", { name: "Go to Today" })).toBeTruthy();
		expect(screen.queryByRole("button")).toBeNull();
		expect(replace).not.toHaveBeenCalled();
	});

	it("goes back with what is wrong only when asked to", async () => {
		const to = "https://claude.ai/api/mcp/auth_callback?error=invalid_request";
		check = () => checked({ error: "response_type is required", redirect_to: to });
		open();
		const button = await screen.findByRole("button", { name: "Go back to claude.ai" });
		expect(screen.queryByRole("button", { name: "Connect" })).toBeNull();
		expect(replace).not.toHaveBeenCalled();
		fireEvent.click(button);
		expect(replace).toHaveBeenCalledWith(to);
	});

	it("points to a token on an API older than signing in", async () => {
		check = () => {
			throw new ApiError(404, "Not Found", "NOT_FOUND");
		};
		open();
		expect(await screen.findByRole("alert")).toHaveTextContent("Use a token from Settings.");
	});
});
