/**
 * A sign-in unlinked here must leave the notice of a new one at once: it would
 * otherwise go on warning of a way in that is closed.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

const { get, actOnWayIn } = vi.hoisted(() => ({ get: vi.fn(), actOnWayIn: vi.fn() }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get };
});
vi.mock("@/features/auth/api/authApi", async () => {
	const actual = await vi.importActual<typeof import("@/features/auth/api/authApi")>(
		"@/features/auth/api/authApi",
	);
	return { ...actual, actOnWayIn };
});

import { provideSession } from "@/shared/session";
import { NewAccessNotice } from "@/widgets/new-access";
import { SingleSignOnSection } from "./SingleSignOnSection";

const GOOGLE = {
	provider: "google",
	provider_name: "Google",
	name: "Mallory",
	email: "mallory@gmail.com",
	linked_at: "2026-12-15T15:56:21.410903+00:00",
};
const WAY = {
	kind: "provider",
	id: "google",
	name: GOOGLE.email,
	provider_name: "Google",
	added_at: GOOGLE.linked_at,
	confirms: false,
	only: false,
	goes_now_with: [{ kind: "passkey", id: "c1" }],
	goes_at: null,
};
const PASSKEY = { ...WAY, kind: "passkey", id: "c1", name: "Mac", confirms: true };

afterEach(() => {
	cleanup();
	localStorage.clear();
	vi.unstubAllGlobals();
});

it("takes an unlinked sign-in out of the notice", async () => {
	provideSession({
		getToken: () => `h.${btoa(JSON.stringify({ sub: "ann" }))}.s`,
		getUserKey: () => null,
		subscribe: () => () => {},
		clear: () => {},
		signOut: async () => {},
	});
	localStorage.setItem("beats:linked-sign-ins-told:v1:ann", "[]");
	// No provider is offered any more; the identity is still listed.
	vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ providers: [] })));
	let me = { identities: [GOOGLE], ways_in: [PASSKEY, WAY] };
	get.mockImplementation(async (path: string) => (path === "/api/account/me" ? me : []));
	actOnWayIn.mockImplementation(async (act) => {
		me = { identities: [], ways_in: [PASSKEY] };
		return { act, goes_at: null };
	});

	render(
		<MemoryRouter>
			<QueryClientProvider client={new QueryClient()}>
				<NewAccessNotice />
				<SingleSignOnSection />
			</QueryClientProvider>
		</MemoryRouter>,
	);
	const notice = () => screen.queryByRole("region", { name: /New linked sign-in/ });
	await waitFor(() => expect(notice()).not.toBeNull());
	fireEvent.click(await screen.findByRole("button", { name: "Unlink" }));
	fireEvent.click(await screen.findByRole("button", { name: "Remove with my passkey" }));

	await waitFor(() => expect(notice()).toBeNull());
	expect(actOnWayIn).toHaveBeenCalledWith({ act: "remove", kind: "provider", id: "google" });
});
