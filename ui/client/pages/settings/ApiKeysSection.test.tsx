/**
 * A key is shown once, so what is pinned is that it is on the page when it is made
 * and gone when it is revoked; and that an API older than keys, which the page may
 * meet since the two ship apart, offers none.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { get, post, del } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), del: vi.fn() }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, post, del };
});

import { ApiError } from "@/shared/api";
import { browserTimeZone } from "@/shared/lib";
import { provideSession } from "@/shared/session";
import { ApiKeysSection } from "./ApiKeysSection";

const KEYS = "/api/account/api-keys";
const kitchen = {
	id: "k1",
	name: "Kitchen",
	created_at: "2026-12-15T10:00:00Z",
	last_used_on: null,
	expires_at: "2027-03-15T10:00:00Z",
	expires_on: "2027-03-15",
	project_ids: ["a"],
	tz: "Europe/Zurich",
};

let listed: () => object[];

beforeEach(() => {
	vi.clearAllMocks();
	localStorage.clear();
	listed = () => [];
	get.mockImplementation(async (path: string) => {
		if (path === KEYS) return listed();
		return path.includes("archived=true") ? [] : [{ id: "a", name: "Acme" }];
	});
	del.mockResolvedValue(undefined);
	provideSession({
		getToken: () => `h.${btoa(JSON.stringify({ sub: "ann" }))}.s`,
		getUserKey: () => null,
		subscribe: () => () => {},
		clear: () => {},
		signOut: async () => {},
	});
});

function open() {
	cleanup();
	render(
		<MemoryRouter>
			<QueryClientProvider
				client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
			>
				<ApiKeysSection />
			</QueryClientProvider>
		</MemoryRouter>,
	);
}

describe("ApiKeysSection", () => {
	it("makes one for the projects picked, and shows it once", async () => {
		localStorage.setItem("beats:api-keys-told:v1:ann", '["k0"]');
		post.mockImplementation(async () => {
			listed = () => [kitchen];
			return { ...kitchen, key: "lpk_secret" };
		});
		open();
		fireEvent.change(await screen.findByLabelText("Key name"), { target: { value: " Kitchen " } });
		fireEvent.click(screen.getByRole("button", { name: "Only some" }));
		const make = screen.getByRole<HTMLButtonElement>("button", { name: "New key" });
		expect(make.disabled).toBe(true);
		fireEvent.click(await screen.findByRole("checkbox", { name: "Acme" }));
		fireEvent.click(make);

		expect(await screen.findByText("lpk_secret")).toBeTruthy();
		expect(screen.getByText(/\/api\/v1\/week" -H "Authorization: Bearer lpk_secret"/)).toBeTruthy();
		expect(post).toHaveBeenCalledWith(KEYS, {
			name: "Kitchen",
			lifetime_days: 90,
			project_ids: ["a"],
			tz: browserTimeZone(),
		});
		// No news to the person who made it.
		expect(localStorage.getItem("beats:api-keys-told:v1:ann")).toBe('["k0","k1"]');
		expect(await screen.findByText("Reads Acme")).toBeTruthy();

		fireEvent.click(screen.getByRole("button", { name: "Revoke the key Kitchen" }));
		await waitFor(() => expect(del).toHaveBeenCalledWith(`${KEYS}/k1`));
		await waitFor(() => expect(screen.queryByText("lpk_secret")).toBeNull());
		expect(screen.queryByRole("list", { name: "Your API keys" })).toBeNull();
	});

	it("is not there where the API has none", async () => {
		listed = () => {
			throw new ApiError(404, "Not found");
		};
		open();
		await waitFor(() => expect(screen.queryByText("API keys")).toBeNull());
	});
});
