/**
 * What could hand an account's code to somebody else: an address that is not the
 * extension's, and a code made without the click.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const { post, isDev } = vi.hoisted(() => ({ post: vi.fn(), isDev: { value: false } }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, post };
});
vi.mock("@/shared/config", async () => {
	const actual = await vi.importActual<typeof import("@/shared/config")>("@/shared/config");
	return {
		...actual,
		config: {
			...actual.config,
			get isDev() {
				return isDev.value;
			},
		},
	};
});

import ConnectBrowserPage from "./ConnectBrowserPage";

const FIREFOX = "https://7a713a4c6b484734ea63f7f9fa671dd69a6082d1.extensions.allizom.org/";
const SOME_CHROME = `https://${"abcdefghijklmnop".repeat(2)}.chromiumapp.org/`;

const realLocation = window.location;
const replace = vi.fn();

beforeEach(() => {
	vi.clearAllMocks();
	isDev.value = false;
	Object.defineProperty(window, "location", {
		configurable: true,
		value: { ...realLocation, replace },
	});
	vi.spyOn(document, "hasFocus").mockReturnValue(true);
	post.mockResolvedValue({ code: "ABC234" });
});
afterEach(() => {
	cleanup();
	Object.defineProperty(window, "location", { configurable: true, value: realLocation });
});

function open(address: string) {
	render(
		<MemoryRouter
			initialEntries={[`/connect-browser?${new URLSearchParams({ redirect_uri: address })}`]}
		>
			<QueryClientProvider client={new QueryClient()}>
				<ConnectBrowserPage />
			</QueryClientProvider>
		</MemoryRouter>,
	);
}

it("sends one code to the extension, behind the #, and only after the click", async () => {
	open(FIREFOX);
	const button = screen.getByRole("button", { name: "Connect" });
	await waitFor(() => expect(button).toBeEnabled());
	expect(post).not.toHaveBeenCalled();
	fireEvent.click(button);
	fireEvent.click(button);
	await waitFor(() => expect(replace).toHaveBeenCalledWith(`${FIREFOX}#code=ABC234`));
	expect(post).toHaveBeenCalledTimes(1);
});

it("makes no code on Cancel", () => {
	open(FIREFOX);
	fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
	expect(replace).toHaveBeenCalledWith(`${FIREFOX}#error=access_denied`);
	expect(post).not.toHaveBeenCalled();
});

it.each([
	"",
	"javascript:alert(1)",
	SOME_CHROME,
	`${FIREFOX}x`,
	FIREFOX.replace("7a71", "0000"),
	FIREFOX.replace(".org/", ".org.example/"),
])("offers nothing to %s", (address) => {
	open(address);
	expect(screen.getByRole("alert")).toBeTruthy();
	expect(screen.queryByRole("button")).toBeNull();
});

it("knows an unpacked extension on the dev server alone", () => {
	isDev.value = true;
	open(SOME_CHROME);
	expect(screen.getByRole("button", { name: "Connect" })).toBeTruthy();
});
