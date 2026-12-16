/**
 * What the suites of `/sign-in` share: the page over the real session store, with only
 * the network answered for. Each mocks the router, the toasts and the passkeys itself.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { clearSessionToken, getSessionToken } from "@/features/auth";
import { provideSession } from "@/shared/session";
import SignIn from "./SignIn";

export const EXP = Math.floor(Date.now() / 1000) + 3600;
export const TOKEN = `h.${btoa(JSON.stringify({ sub: "ann", exp: EXP }))}.s`;
export const AT = "2026-12-16T09:00:00Z";

type Answer = { status?: number; body?: unknown } | "lost";
export const refusal = (status: number, code: string, detail = code) => ({
	status,
	body: { detail, code },
});
/** What each path answers, in turn: the last one stays. */
export const answers: Record<string, Answer[]> = {};
export const sent: { path: string; body: Record<string, unknown> }[] = [];

function answer(path: string): Response {
	const left = answers[path] ?? [{ status: 404, body: { detail: `nothing at ${path}` } }];
	const next = left.length > 1 ? left.shift() : left[0];
	if (!next || next === "lost") throw new TypeError("Failed to fetch");
	const { status = 200, body = {} } = next;
	return new Response(status === 204 ? null : JSON.stringify(body), { status });
}

export function reopen(at = "/sign-in") {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	return render(
		<QueryClientProvider client={client}>
			<MemoryRouter initialEntries={[at]}>
				<SignIn />
			</MemoryRouter>
		</QueryClientProvider>,
	);
}

export const button = (name: string) => screen.queryByRole("button", { name });
export const press = async (name: string) =>
	act(async () => {
		fireEvent.click(await screen.findByRole("button", { name }));
	});
export const type = (label: string, value: string) =>
	fireEvent.change(screen.getByLabelText(label), { target: { value } });
export const posted = (path: string) => sent.filter((s) => s.path === path).map((s) => s.body);

/** Nobody signed in, and the API answering with these. */
export function setUp(with_: Record<string, Answer[]>): void {
	localStorage.clear();
	sessionStorage.clear();
	clearSessionToken();
	provideSession({
		getToken: getSessionToken,
		getUserKey: () => null,
		subscribe: () => () => {},
		clear: clearSessionToken,
		signOut: async () => {},
	});
	sent.length = 0;
	for (const path of Object.keys(answers)) delete answers[path];
	Object.assign(answers, with_);
	vi.stubGlobal(
		"fetch",
		vi.fn(async (url: string, init?: RequestInit) => {
			const path = new URL(url, "http://here.test").pathname;
			if (init?.method === "POST") sent.push({ path, body: JSON.parse(String(init.body ?? "{}")) });
			return answer(path);
		}),
	);
}

export function tearDown(): void {
	cleanup();
	clearSessionToken();
	vi.unstubAllGlobals();
}
