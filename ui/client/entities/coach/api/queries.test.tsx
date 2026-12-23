import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";

const { get, del } = vi.hoisted(() => ({ get: vi.fn(), del: vi.fn() }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, del };
});

import { useCoachBrief, useDeleteCoachData } from "./queries";

afterEach(cleanup);

it("gives no page a deleted brief from the cache", async () => {
	const client = new QueryClient();
	const wrapper = ({ children }: { children: ReactNode }) => (
		<QueryClientProvider client={client}>{children}</QueryClientProvider>
	);
	// Today is opened and left again.
	const brief = { date: "2026-12-23", body: "Acme has 12 hours left this week." };
	get.mockResolvedValue(brief);
	const today = renderHook(() => useCoachBrief(), { wrapper });
	await waitFor(() => expect(today.result.current.data).toEqual(brief));
	today.unmount();

	del.mockResolvedValue({ status: "ok" });
	const deletion = renderHook(() => useDeleteCoachData(), { wrapper });
	await act(() => deletion.result.current.mutateAsync());

	// Opened again, and the API has not answered yet.
	get.mockReturnValue(new Promise(() => {}));
	const again = renderHook(() => useCoachBrief(), { wrapper });
	expect(again.result.current.data).toBeUndefined();
});
