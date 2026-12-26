import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const { get, post, del, warning } = vi.hoisted(() => ({
	get: vi.fn(),
	post: vi.fn(),
	del: vi.fn(),
	warning: vi.fn(),
}));

vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, post, del };
});
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning } }));

import { GoogleHealthSection } from "./GoogleHealthSection";

const OFF = {
	available: true,
	connected: false,
	ended: false,
	sleep: false,
	heart: false,
	assistant_reads: false,
	read_at: null,
	days_kept: false,
};
const ON = { ...OFF, connected: true, sleep: true, heart: true, read_at: "2026-12-26T08:00:00Z" };

function show() {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	render(
		<QueryClientProvider client={client}>
			<GoogleHealthSection />
		</QueryClientProvider>,
	);
}

beforeEach(() => vi.clearAllMocks());
afterEach(() => {
	cleanup();
	window.history.replaceState({}, "", "/");
});

it("says nothing on a server without it", async () => {
	get.mockResolvedValue({ ...OFF, available: false });
	show();
	await waitFor(() => expect(get).toHaveBeenCalled());
	expect(screen.queryByRole("heading")).not.toBeInTheDocument();
});

it("asks about the assistant by itself, unticked, before Google's page", async () => {
	get.mockResolvedValue(OFF);
	show();
	await userEvent.click(await screen.findByRole("button", { name: "Connect Google Health" }));
	expect(screen.getByRole("checkbox")).not.toBeChecked();
	get.mockRejectedValue(new Error("stop here"));
	await userEvent.click(screen.getByRole("button", { name: "Agree and go to Google" }));
	expect(get).toHaveBeenLastCalledWith("/api/google-health/auth-url?assistant_reads=false");
	await userEvent.click(screen.getByRole("checkbox"));
	await userEvent.click(screen.getByRole("button", { name: "Agree and go to Google" }));
	expect(get).toHaveBeenLastCalledWith("/api/google-health/auth-url?assistant_reads=true");
});

it("lets the days kept after disconnecting be deleted, offered or not", async () => {
	get.mockResolvedValue({ ...OFF, available: false, days_kept: true });
	del.mockResolvedValue({ revoked: true });
	show();
	await userEvent.click(await screen.findByRole("button", { name: "Delete the days kept" }));
	expect(screen.queryByRole("button", { name: "Keep the days" })).not.toBeInTheDocument();
	await userEvent.click(screen.getByRole("button", { name: "Delete the days" }));
	expect(del).toHaveBeenCalledWith("/api/google-health?figures=delete");
});

it("hands over what Google sent back, once", async () => {
	get.mockResolvedValue(OFF);
	post.mockResolvedValue({ connected: true });
	window.history.replaceState({}, "", "/settings?google-health=callback&code=c&state=s");
	show();
	await waitFor(() =>
		expect(post).toHaveBeenCalledWith("/api/google-health/connect?code=c&state=s"),
	);
	expect(window.location.search).toBe("");
});

it("asks what becomes of the days, and says when Google didn't confirm", async () => {
	get.mockResolvedValue(ON);
	del.mockResolvedValue({ revoked: false });
	show();
	await userEvent.click(await screen.findByRole("button", { name: "Disconnect" }));
	expect(del).not.toHaveBeenCalled();
	await userEvent.click(screen.getByRole("button", { name: "Delete the days" }));
	expect(del).toHaveBeenCalledWith("/api/google-health?figures=delete");
	await waitFor(() => expect(warning).toHaveBeenCalled());
});
