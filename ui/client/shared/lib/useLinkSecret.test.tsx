import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import { useLinkSecret } from "./useLinkSecret";

function opened(address: string) {
	const wrapper = ({ children }: { children: ReactNode }) => (
		<MemoryRouter initialEntries={[address]}>
			<Routes>
				<Route path="/r/:token?" element={children} />
			</Routes>
		</MemoryRouter>
	);
	return renderHook(() => ({ secret: useLinkSecret(), at: useLocation() }), { wrapper }).result
		.current;
}

describe("useLinkSecret", () => {
	it("reads what is behind the #", () => {
		expect(opened("/r#tok_en-1").secret).toBe("tok_en-1");
	});

	it("opens a link from before, and takes the secret out of what is sent", () => {
		const { secret, at } = opened("/r/tok_en-1");
		expect(secret).toBe("tok_en-1");
		expect([at.pathname, at.hash]).toEqual(["/r", "#tok_en-1"]);
	});

	it("reads an address cut short, or broken, as no secret", () => {
		expect(opened("/r").secret).toBe("");
		expect(opened("/r#%E0%A4%A").secret).toBe("");
	});
});
