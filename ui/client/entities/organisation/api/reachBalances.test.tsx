/**
 * What a choice of hours does to the balance, asked only while there is a choice:
 * a query that is off goes on showing what its key holds.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { expect, it, vi } from "vitest";
import type { ContractReach } from "../model";
import { useReachBalances } from "./queries";

const fetchReachBalances = vi.hoisted(() => vi.fn(async () => ({ current: 12, chosen: -3.5 })));
vi.mock("./organisationApi", async () => ({
	...(await vi.importActual<object>("./organisationApi")),
	fetchReachBalances,
}));

it("tells nothing once the choice is taken back, not the last one's balance", async () => {
	const client = new QueryClient();
	const { result, rerender } = renderHook(
		({ reach }: { reach: ContractReach | null | undefined }) =>
			useReachBalances("o1", "p1", "u1", reach),
		{
			initialProps: { reach: undefined as ContractReach | null | undefined },
			wrapper: ({ children }: { children: ReactNode }) => (
				<QueryClientProvider client={client}>{children}</QueryClientProvider>
			),
		},
	);
	expect(fetchReachBalances).not.toHaveBeenCalled();
	rerender({ reach: null });
	await waitFor(() => expect(result.current.data).toEqual({ current: 12, chosen: -3.5 }));
	rerender({ reach: undefined });
	expect(result.current.data).toBeUndefined();
});
