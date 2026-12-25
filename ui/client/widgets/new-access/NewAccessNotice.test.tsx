/**
 * The notice is the only way the person hears of an assistant somebody else
 * connected, a passkey they added or a sign-in they linked, so what is pinned is
 * that it can't pass unsaid: not through what another account or a browser with
 * no memory holds, nor through storage that fails. And that it cries no wolf:
 * not over what it has been told, nor what was made here.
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

import { assistantsQuery } from "@/features/assistant-access";
import { rememberActed, rememberOwn } from "@/features/auth";
import * as authApi from "@/features/auth/api/authApi";
import { ApiError } from "@/shared/api";
import { provideSession } from "@/shared/session";
import { NewAccessNotice } from "./NewAccessNotice";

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

const passkey = (id: string, days: number, device_name: string | null = "Mac") => ({
	id,
	device_name,
	// The API writes these with no offset.
	created_at: daysAgo(days).replace("Z", ""),
});
const link = (days: number, email = "ann@gmail.com") => ({
	provider: "google",
	provider_name: "Google",
	name: "Ann",
	email,
	linked_at: daysAgo(days).replace("Z", "+00:00"),
});

let connected: object[];
/** The API keys, or none from an API older than they are. */
let keys: object[] | null;
let passkeys: ReturnType<typeof passkey>[];
let links: (ReturnType<typeof link> & { gone?: boolean })[];
/** When each is to go, by its id. */
let going: Record<string, string>;

/** The API's own reading of them, for an account whose links may have lost their provider. */
function waysIn() {
	const ways = [
		...passkeys.map((p) => ({ kind: "passkey", id: p.id, name: p.device_name, works: true })),
		...links.map((l) => ({ kind: "provider", id: l.provider, name: l.email, works: !l.gone })),
	];
	return ways.map(({ works, ...way }) => ({
		...way,
		provider_name: way.kind === "provider" ? "Google" : null,
		added_at: daysAgo(1),
		signs_in: works,
		confirms: works,
		only: !ways.some((other) => other.works && other.id !== way.id),
		goes_now_with: [],
		goes_at: going[way.id] ?? null,
	}));
}
/** Paths that can't be read. */
let down: string[];
/** What `/me` says of addresses: nothing, from an API older than they are. */
let owned: { sends_mail?: boolean; addresses?: object[]; second_factor?: object };
const address = (name: string, proved_at: string | null, main = false) => ({
	address: name,
	main,
	proved_at,
	signs_in_since: null,
});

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
	at = "/",
) {
	cleanup();
	get.mockClear();
	render(
		<MemoryRouter initialEntries={[at]}>
			<QueryClientProvider client={client}>
				<NewAccessNotice />
			</QueryClientProvider>
		</MemoryRouter>,
	);
	await waitFor(() => expect(get).toHaveBeenCalledTimes(4));
	await waitFor(() => expect(client.isFetching()).toBe(0));
	// The cache tells its readers in a task of its own, and a "not shown" read
	// before it would pass for nothing.
	await act(() => new Promise((resolve) => setTimeout(resolve, 5)));
	return client;
}

const shown = () => screen.queryByRole("region", { name: /new .* your account/i });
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
	keys = [];
	passkeys = [];
	links = [];
	going = {};
	down = [];
	owned = {};
	get.mockImplementation(async (path: string) => {
		if (down.includes(path)) throw new Error("down");
		if (path === "/api/account/credentials") return passkeys;
		if (path === "/api/account/api-keys") {
			if (keys === null) throw new ApiError(404, "Not found");
			return keys;
		}
		if (path === "/api/account/me") {
			return { identities: links, ways_in: waysIn(), ...owned };
		}
		return connected;
	});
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
			expect.stringMatching(/^Assistant Claude from claude\.ai was connected on .*\d{4}\.$/),
			expect.stringMatching(/^Assistant Script was connected with a token on .*\d{4}\.$/),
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
		rememberOwn("assistant", "t1");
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

describe("a new API key", () => {
	const key = {
		id: "k1",
		name: "Spreadsheet",
		created_at: daysAgo(1),
		last_used_on: null,
		expires_at: daysAgo(-89),
		expires_on: "2027-03-15",
		project_ids: null,
		tz: "UTC",
	};

	it("is said, with where to revoke it, until the person answers", async () => {
		keys = [key];
		await openApp();
		expect(named()).toEqual([expect.stringMatching(/^API key Spreadsheet was made on .*\d{4}\.$/)]);
		expect(shown()).toHaveTextContent("revoke it and sign out everywhere: whoever made it");
		expect(screen.getByRole("link", { name: "Your API keys" })).toBeTruthy();
		itWasMe();
		await openApp();
		expect(shown()).toBeNull();
	});

	it("doesn't hold up the rest where the API has none", async () => {
		keys = null;
		owned = { sends_mail: true, addresses: [address("ann@example.com", null, true)] };
		await openApp();
		expect(screen.queryByText(/ann@example\.com/)).not.toBeNull();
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
		rememberOwn("assistant", "t1");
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

it("says nothing when nothing can be read", async () => {
	down = [
		"/api/account/api-keys",
		"/api/account/mcp-tokens",
		"/api/account/credentials",
		"/api/account/me",
	];
	await openApp();
	expect(shown()).toBeNull();
	expect(localStorage).toHaveLength(0);
});

describe("a new passkey or linked sign-in", () => {
	/** A browser that knows the account by one passkey, a year old. */
	const laptop = passkey("p1", 365, "Laptop");
	beforeEach(async () => {
		passkeys = [laptop];
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is said by name and day, until the person answers", async () => {
		passkeys = [laptop, passkey("p2", 1)];
		await openApp();
		expect(shown()).toHaveAccessibleName("New passkey on your account");
		expect(named()).toEqual([expect.stringMatching(/^Passkey Mac was added on .*\d{4}\.$/)]);

		itWasMe();
		expect(shown()).toBeNull();
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is said with the provider and the address, which tell it from one's own", async () => {
		links = [link(1, "mallory@gmail.com")];
		await openApp();
		expect(shown()).toHaveAccessibleName("New linked sign-in on your account");
		expect(named()).toEqual([
			expect.stringMatching(/^Google sign-in mallory@gmail\.com was linked on .*\d{4}\.$/),
		]);
	});

	it("is said though its passkey has no name, or is now the oldest way in", async () => {
		passkeys = [passkey("p2", 60, null)];
		await openApp();
		expect(named()).toEqual([expect.stringMatching(/^A passkey with no name was added on/)]);
	});

	it("is said though it was added under the id of one that was there", async () => {
		// Whoever adds a passkey chooses its id, and may have removed the first.
		passkeys = [{ ...laptop, created_at: daysAgo(1) }];
		await openApp();
		expect(named()).toEqual([expect.stringContaining("Laptop")]);
	});

	it("is said when another account is linked in place of the one there was", async () => {
		links = [link(30)];
		await openApp();
		itWasMe();
		links = [link(1, "mallory@gmail.com")];
		await openApp();
		expect(named()).toEqual([expect.stringContaining("mallory@gmail.com")]);
	});

	it("is no news when it was made in this browser", async () => {
		const mine = link(0);
		const second = passkey("p2", 1);
		rememberOwn("passkey", second.created_at);
		rememberOwn("link", mine.linked_at);
		passkeys = [laptop, second, passkey("p3", 0, "Stranger's")];
		links = [mine];
		await openApp();
		expect(named()).toEqual([expect.stringContaining("Stranger's")]);
	});

	it("shares one notice with the others, newest first", async () => {
		connected = [claude];
		passkeys = [laptop, passkey("p2", 3)];
		links = [link(2)];
		await openApp();
		expect(shown()).toHaveAccessibleName("3 new ways into your account");
		expect(named()).toEqual([
			expect.stringContaining("Claude"),
			expect.stringContaining("Google"),
			expect.stringContaining("Mac"),
		]);
		itWasMe();
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is said though one of the other lists can't be read", async () => {
		down = ["/api/account/me", "/api/account/mcp-tokens"];
		passkeys = [laptop, passkey("p2", 1)];
		await openApp();
		expect(named()).toHaveLength(1);
	});
});

describe("what to do if it wasn't them", () => {
	const hrefs = () =>
		within(shown() as HTMLElement)
			.getAllByRole("link")
			.map((a) => a.getAttribute("href"));
	const SECURITY = "/settings?tab=security";
	const ASSISTANTS = "/settings?tab=integrations";

	it("is to revoke an assistant and sign out everywhere", async () => {
		connected = [claude];
		await openApp();
		expect(shown()).toHaveTextContent("revoke it and sign out everywhere");
		expect(hrefs()).toEqual([ASSISTANTS, SECURITY]);
	});

	it("is to remove a passkey before signing out, which it outlives", async () => {
		passkeys = [passkey("p1", 365), passkey("p2", 1)];
		await openApp();
		expect(shown()).toHaveTextContent("remove it first and then sign out everywhere");
		expect(hrefs()).toEqual([SECURITY]);
	});

	it("is both when there are both", async () => {
		connected = [claude];
		passkeys = [passkey("p1", 365)];
		links = [link(1)];
		await openApp();
		expect(shown()).toHaveTextContent("one of them wasn't you, remove or revoke it first");
		expect(hrefs()).toEqual([ASSISTANTS, SECURITY]);
	});

	it.each([
		["passkey", () => (passkeys = [passkey("p1", 1)])],
		["linked sign-in", () => (links = [link(1)])],
	])("is not to sign out where the %s is the only way in left", async (_, left) => {
		left();
		await openApp();
		expect(shown()).toHaveTextContent("don't sign out");
		expect(shown()).not.toHaveTextContent("sign out everywhere");
		// Nor to add one: what came before it could take that away at once.
		expect(shown()).toHaveTextContent("Write to");
	});

	it("is the usual thing for an only passkey beside a linked sign-in", async () => {
		links = [link(365)];
		passkeys = [passkey("p1", 1)];
		await openApp();
		expect(shown()).toHaveTextContent("remove it first and then sign out everywhere");
	});

	it("is not to sign out where the linked sign-in beside it works no more", async () => {
		// Its provider is gone, so the API keeps the passkey as the last way in.
		links = [{ ...link(365), gone: true }];
		passkeys = [passkey("p1", 1)];
		await openApp();
		expect(shown()).toHaveTextContent("don't sign out");
	});
});

describe("an address on the account", () => {
	const home = address("ann@home.test", daysAgo(90), true);
	beforeEach(async () => {
		owned = { sends_mail: true, addresses: [home] };
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is said when it was confirmed, until the person answers", async () => {
		owned.addresses = [home, address("mallory@gmail.test", daysAgo(1))];
		await openApp();
		expect(shown()).toHaveAccessibleName("New email address on your account");
		expect(named()).toEqual([
			expect.stringMatching(/^Email address mallory@gmail\.test was confirmed on .*\d{4}\.$/),
		]);
		expect(shown()).toHaveTextContent("remove it and sign out everywhere");
		itWasMe();
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is not called a way in, beside one", async () => {
		passkeys = [passkey("p2", 1)];
		links = [link(365)];
		owned.addresses = [home, address("mallory@gmail.test", daysAgo(2))];
		await openApp();
		expect(shown()).toHaveAccessibleName("3 new things on your account");
		// The one that outlives a sign-out decides what to do.
		expect(shown()).toHaveTextContent("remove it first and then sign out everywhere");
	});
});

describe("an address that signs in", () => {
	const confirmed = daysAgo(3);
	const opens = (since: string, only = false) => {
		owned = {
			sends_mail: true,
			addresses: [{ ...address("ana@home.test", confirmed, true), signs_in_since: since }],
			...(only && {
				ways_in: [{ kind: "address", id: "ana@home.test", added_at: since, only, goes_at: null }],
			}),
		} as typeof owned;
	};

	it("is news to a browser that knew the address", async () => {
		owned = { sends_mail: true, addresses: [address("ana@home.test", confirmed, true)] };
		await openApp();
		itWasMe();
		opens(daysAgo(1));
		await openApp();
		expect(named()).toEqual([
			expect.stringMatching(/^Email address ana@home\.test was allowed to sign you in on /),
		]);
		expect(shown()).toHaveTextContent("stop it signing you in, remove the address, and then");
		itWasMe();
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is said once where the address is as new, and answered once", async () => {
		opens(daysAgo(1));
		await openApp();
		// The confirming may have been theirs, and the rest a stranger's: each has its day.
		expect(named()).toEqual([
			expect.stringMatching(/was confirmed on .*\d{4} and allowed to sign you in on .*\d{4}\.$/),
		]);
		itWasMe();
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is not to be signed out of where it is the only way in", async () => {
		opens(daysAgo(1), true);
		await openApp();
		expect(shown()).toHaveTextContent("If ana@home.test wasn't you, don't sign out");
		expect(shown()).not.toHaveTextContent("remove it");
		owned.addresses?.push(address("mallory@gmail.test", daysAgo(1)));
		await openApp();
		expect(shown()).toHaveTextContent("If another email address wasn't you, remove it. If ana@");
	});
});

describe("the offer to confirm the address", () => {
	const offer = () => screen.queryByRole("region", { name: "Confirm your email address" });
	beforeEach(() => {
		owned = { sends_mail: true, addresses: [address("ann@home.test", null, true)] };
	});

	it("is made once, whatever the answer", async () => {
		await openApp();
		expect(offer()).toHaveTextContent("ann@home.test");
		fireEvent.click(screen.getByRole("button", { name: "Not now" }));
		expect(offer()).toBeNull();
		await openApp();
		expect(offer()).toBeNull();
	});

	it("waits for a warning to be answered", async () => {
		passkeys = [passkey("p1", 1)];
		await openApp();
		expect(shown()).not.toBeNull();
		expect(offer()).toBeNull();
		itWasMe();
		expect(offer()).not.toBeNull();
	});

	it("is not made over the settings it would lead to", async () => {
		await openApp(undefined, "/settings?tab=security");
		expect(offer()).toBeNull();
		await openApp(undefined, "/settings");
		expect(offer()).not.toBeNull();
	});

	it("is not made for an address that is confirmed, or nobody's", async () => {
		owned.addresses = [address("ann@home.test", daysAgo(90), true)];
		await openApp();
		expect(offer()).toBeNull();
		owned.addresses = [];
		await openApp();
		expect(offer()).toBeNull();
	});
});

describe("a way in that is to go", () => {
	const said = () => screen.queryByRole("region", { name: /to be removed/ });
	beforeEach(() => {
		passkeys = [passkey("p1", 365, "Laptop"), passkey("p2", 1)];
		going = { p1: "2026-12-23T12:00:00Z" };
	});

	it("is said with its day, before what is new", async () => {
		await openApp();
		expect(said()).toHaveTextContent("Passkey Laptop signs you in until Dec 23, 2026.");
		expect(shown()).toBeNull();
	});

	it("is said no more once it turns out to be gone", async () => {
		const client = await openApp();
		vi.spyOn(authApi, "actOnWayIn").mockImplementation(async () => {
			passkeys = [passkey("p2", 1)];
			throw new ApiError(404, "It isn't on your account any more.", "WAY_IN_NOT_FOUND");
		});
		fireEvent.click(screen.getByRole("button", { name: "Keep it" }));
		fireEvent.click(await screen.findByRole("button", { name: "Keep it with my passkey" }));
		await waitFor(() => expect(said()).toBeNull());
		expect(client.isFetching()).toBe(0);
	});

	it("can be put away, until the app is opened again", async () => {
		await openApp();
		fireEvent.click(screen.getByRole("button", { name: "Hide for now" }));
		expect(said()).toBeNull();
		expect(named()).toEqual([expect.stringContaining("Mac")]);
		await openApp();
		expect(said()).not.toBeNull();
	});
});

describe("a browser that has never been told of passkeys or linked sign-ins", () => {
	it("says nothing of those made here before it had read what there was", async () => {
		// As at a sign-up, and for the passkey added a minute later.
		const first = passkey("p1", 2);
		const second = passkey("p2", 1);
		rememberOwn("passkey", first.created_at);
		rememberOwn("passkey", second.created_at);
		passkeys = [first, second, passkey("p3", 0, "Stranger's")];
		await openApp();
		expect(named()).toEqual([expect.stringContaining("Stranger's")]);
	});

	it("says a recent one though it is the oldest there is", async () => {
		// A stranger may have removed the one the account was made with.
		passkeys = [passkey("p9", 5, "Stranger's")];
		await openApp();
		expect(named()).toEqual([expect.stringContaining("Stranger's")]);
	});

	it("takes the older ones as known, whatever it remembers of assistants", async () => {
		localStorage.setItem("beats:assistants-told:v1:ann", '["o1"]');
		connected = [old, script];
		passkeys = [passkey("p1", 300), passkey("p2", 200), passkey("p3", 3, "New one")];
		links = [link(100)];
		await openApp();
		expect(named()).toEqual([
			expect.stringContaining("Script"),
			expect.stringContaining("New one"),
		]);
	});
});

describe("the authenticator app", () => {
	const app = (on_since: string | null, goes_at: string | null = null) => ({
		second_factor: {
			offered: true,
			on_since,
			goes_at,
			goes_now_with: [],
			recovery_codes_left: 10,
		},
	});
	const off = () => screen.queryByRole("region", { name: "Your authenticator app was turned off" });
	beforeEach(async () => {
		owned = app(null);
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is said as it is turned on, with to turn it off before signing out", async () => {
		owned = app(daysAgo(1));
		await openApp();
		expect(shown()).toHaveAccessibleName("New authenticator app on your account");
		expect(shown()).toHaveTextContent("turn it off first");
		itWasMe();
		await openApp();
		expect(shown()).toBeNull();
	});

	it("is said as it is turned off, where this browser knew it, until answered", async () => {
		rememberOwn("app", daysAgo(30));
		// An older API says nothing of it, which is not that it is off.
		owned = {};
		await openApp();
		expect(off()).toBeNull();

		owned = app(null);
		await openApp();
		expect(off()).not.toBeNull();
		itWasMe();
		await openApp();
		expect(off()).toBeNull();
	});

	it("is the only thing to turn off beside something else that is new", async () => {
		owned = app(daysAgo(1));
		passkeys = [passkey("p1", 1), passkey("p2", 2)];
		await openApp();
		expect(shown()).toHaveTextContent("If the authenticator app wasn't you, turn it off first");
		expect(shown()).toHaveTextContent("then sign out everywhere");
	});

	// Another tab's answer about the account can be a day old.
	it("is no news in another tab as the person turns it on or off in this one", async () => {
		const since = new Date(Date.now() + 1000).toISOString();
		rememberOwn("app", since);
		await openApp();
		expect(off()).toBeNull();

		owned = app(since);
		await openApp();
		act(() =>
			rememberActed({ act: { act: "remove", kind: "second_factor", id: "app" }, goes_at: null }),
		);
		expect(shown()).toBeNull();
		owned = app(null);
		await openApp();
		expect(off()).toBeNull();
	});

	it("is not passed over by the answer to something else that is new", async () => {
		rememberOwn("app", daysAgo(30));
		links = [link(1)];
		await openApp();
		expect(off()).toBeNull();
		itWasMe();
		expect(off()).not.toBeNull();
	});

	it("is said to go off before anything else, and can be kept", async () => {
		owned = app(daysAgo(1), new Date(Date.now() + 5 * 86_400_000).toISOString());
		await openApp();
		const region = screen.getByRole("region", { name: /is to be turned off/ });
		expect(shown()).toBeNull();
		fireEvent.click(within(region).getByRole("button", { name: "Keep it" }));
		const dialog = await screen.findByRole("dialog");
		expect(within(dialog).getByLabelText("Code from your app")).toBeTruthy();
	});
});
