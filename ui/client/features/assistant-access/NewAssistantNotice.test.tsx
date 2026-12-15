/**
 * The notice is the only way the person hears of an assistant somebody else
 * connected, so what is pinned is that it can't pass unsaid: not through what
 * another account or a browser with no memory holds, nor through storage that
 * fails; and that once answered it stays answered.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get };
});

import { provideSession } from "@/shared/session";
import { assistantsQuery } from "./assistants";
import { NewAssistantNotice } from "./NewAssistantNotice";
import { rememberOwnAssistant } from "./told";

const daysAgo = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString();

const claude = {
	id: "c1",
	name: "Claude",
	created_at: daysAgo(1),
	connected_by: "sign_in",
	client_domain: "claude.ai",
};
const script = { id: "t1", name: "Script", created_at: daysAgo(2), connected_by: "token" };
const old = { id: "o1", name: "Old one", created_at: daysAgo(40), connected_by: "token" };

let connected: object[];

function signInAs(account: string) {
	const token = `h.${btoa(JSON.stringify({ sub: account }))}.s`;
	provideSession({
		getToken: () => token,
		getUserKey: () => null,
		subscribe: () => () => {},
		clear: () => {},
		signOut: async () => {},
	});
}

/** The app opened afresh: nothing carried over but what the browser stored. */
async function openApp(
	client = new QueryClient({ defaultOptions: { queries: { retry: false } } }),
) {
	cleanup();
	get.mockClear();
	render(
		<MemoryRouter>
			<QueryClientProvider client={client}>
				<NewAssistantNotice />
			</QueryClientProvider>
		</MemoryRouter>,
	);
	await waitFor(() => expect(get).toHaveBeenCalledOnce());
	await waitFor(() => expect(client.isFetching()).toBe(0));
	// The cache tells its readers in a task of its own, and a "not shown" read
	// before it would pass for nothing.
	await act(() => new Promise((resolve) => setTimeout(resolve, 5)));
	return client;
}

const shown = () => screen.queryByRole("region", { name: /new assistants? on your account/i });
const named = () => {
	const notice = shown();
	return notice
		? within(notice)
				.queryAllByRole("listitem")
				.map((li) => li.textContent)
		: [];
};
const itWasMe = () =>
	fireEvent.click(screen.getByRole("button", { name: /It was me|They were all me/ }));

beforeEach(() => {
	localStorage.clear();
	connected = [];
	get.mockImplementation(async () => connected);
	signInAs("ann");
});
afterEach(() => {
	cleanup();
	vi.restoreAllMocks();
});

/** A browser the account has used before, with `old` known to it. */
async function knownBrowser() {
	connected = [old];
	await openApp();
	expect(shown()).toBeNull();
}

describe("a new assistant", () => {
	it("is said with its site, or that it has a token, until the person answers, once", async () => {
		await knownBrowser();
		connected = [old, script, claude];
		await openApp();
		expect(named()).toEqual([
			expect.stringMatching(/^Claude from claude\.ai was connected on .*\d{4}\.$/),
			expect.stringMatching(/^Script was connected with a token on .*\d{4}\.$/),
		]);
		// The list scrolls, so how many there are is said outside it.
		expect(shown()).toHaveAccessibleName(/^2 new assistants/);

		// Not answered, so said again.
		await openApp();
		expect(named()).toHaveLength(2);

		itWasMe();
		expect(shown()).toBeNull();
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is said however old it is, in a browser that knew the account without it", async () => {
		await knownBrowser();
		connected = [old, { ...claude, created_at: daysAgo(60) }];
		await openApp();
		expect(named()).toHaveLength(1);
	});

	it("is said though another of the same name and site was dismissed", async () => {
		connected = [claude];
		await openApp();
		itWasMe();
		connected = [claude, { ...claude, id: "c2" }];
		await openApp();
		expect(named()).toHaveLength(1);
	});

	it("goes when it is revoked in Settings", async () => {
		connected = [claude];
		const client = await openApp();
		expect(shown()).not.toBeNull();
		client.setQueryData(assistantsQuery().queryKey, []);
		await waitFor(() => expect(shown()).toBeNull());
	});

	it("is no news when its token was made in this browser", async () => {
		await knownBrowser();
		rememberOwnAssistant("t1");
		connected = [old, script, claude];
		await openApp();
		expect(named()).toEqual([expect.stringContaining("Claude")]);
	});

	it("is dismissed in every tab of the browser", async () => {
		connected = [claude];
		await openApp();
		const key = "beats:assistants-told:v1:ann";
		localStorage.setItem(key, '["c1"]');
		fireEvent(window, new StorageEvent("storage", { key }));
		expect(shown()).toBeNull();
	});
});

describe("what the browser remembers", () => {
	it("is nothing on a first visit, which says the recent ones alone", async () => {
		connected = [old, claude];
		await openApp();
		expect(named()).toEqual([expect.stringContaining("Claude")]);

		itWasMe();
		await openApp();
		expect(shown()).toBeNull();
	});

	it("keeps a recent one as news past the fortnight, until it is answered", async () => {
		connected = [old, claude];
		await openApp();
		connected = [old, { ...claude, created_at: daysAgo(20) }];
		await openApp();
		expect(named()).toHaveLength(1);
	});

	it("is this browser's own: a dismissal elsewhere does not count here", async () => {
		connected = [claude];
		await openApp();
		itWasMe();

		localStorage.clear(); // another browser
		await openApp();
		expect(named()).toHaveLength(1);
	});

	it("is each account's own, in one browser and one tab", async () => {
		connected = [claude];
		const client = await openApp();
		itWasMe();

		signInAs("bob");
		connected = [old, { ...claude, name: "Bob's Claude" }];
		await openApp(client);
		expect(named()).toEqual([expect.stringContaining("Bob's Claude")]);

		signInAs("ann");
		connected = [claude];
		await openApp();
		expect(shown()).toBeNull();
	});

	it("keeps a token made in another tab when this tab's older list is dismissed", async () => {
		connected = [claude];
		await openApp();
		rememberOwnAssistant("t1");
		itWasMe();
		connected = [script, claude];
		await openApp();
		expect(shown()).toBeNull();
	});

	it("can be nothing at all: where storage throws, the notice works and comes back", async () => {
		vi.spyOn(localStorage, "getItem").mockImplementation(() => {
			throw new Error("denied");
		});
		vi.spyOn(localStorage, "setItem").mockImplementation(() => {
			throw new Error("denied");
		});
		connected = [old, claude];
		await openApp();
		expect(named()).toHaveLength(1);
		itWasMe();
		expect(shown()).toBeNull();
		await openApp();
		expect(named()).toHaveLength(1);
	});
});

it("says nothing when the list can't be read", async () => {
	get.mockRejectedValue(new Error("down"));
	await openApp();
	expect(shown()).toBeNull();
	expect(localStorage).toHaveLength(0);
});
