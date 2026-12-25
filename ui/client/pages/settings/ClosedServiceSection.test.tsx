import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const { get, del, toastError } = vi.hoisted(() => ({
	get: vi.fn(),
	del: vi.fn(),
	toastError: vi.fn(),
}));

vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, del };
});
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: toastError } }));

import { ClosedServiceSection } from "./ClosedServiceSection";

function show() {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	render(
		<QueryClientProvider client={client}>
			<ClosedServiceSection service="oura" />
		</QueryClientProvider>,
	);
}

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

it("says nothing to somebody who never connected it", async () => {
	get.mockResolvedValue({ connected: false });
	show();
	await waitFor(() => expect(get).toHaveBeenCalledWith("/api/oura/status"));
	expect(screen.queryByRole("heading")).not.toBeInTheDocument();
});

it("lets somebody who did remove what is kept, and is gone then", async () => {
	get.mockResolvedValueOnce({ connected: true }).mockResolvedValue({ connected: false });
	del.mockResolvedValue({ disconnected: true });
	show();
	await userEvent.click(await screen.findByRole("button", { name: "Remove Oura" }));
	expect(del).toHaveBeenCalledWith("/api/oura/disconnect");
	await waitFor(() => expect(screen.queryByRole("heading")).not.toBeInTheDocument());
});

it("stays, and says so, when removing fails", async () => {
	get.mockResolvedValue({ connected: true });
	del.mockRejectedValue(new Error("boom"));
	show();
	await userEvent.click(await screen.findByRole("button", { name: "Remove Oura" }));
	await waitFor(() => expect(toastError).toHaveBeenCalledWith("boom"));
	expect(screen.getByRole("button", { name: "Remove Oura" })).toBeEnabled();
});
