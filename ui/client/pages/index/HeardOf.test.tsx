import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const post = vi.hoisted(() => vi.fn(() => Promise.resolve()));
const config = vi.hoisted(() => ({ apiBaseUrl: "https://api.example" }));
vi.mock("@/shared/api", () => ({ post }));
vi.mock("@/shared/config", () => ({ APP_NAME: "TheApp", config }));
vi.mock("@/shared/session", () => ({ useSessionUserKey: () => "ana" }));

import { HeardOf } from "./HeardOf";

const question = () => screen.queryByText("Where did you hear of TheApp?");

beforeEach(() => {
	window.localStorage.clear();
	post.mockClear();
	config.apiBaseUrl = "https://api.example";
});
afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

it("sends the place alone, and never asks this account here again", () => {
	render(<HeardOf />);
	fireEvent.click(screen.getByRole("button", { name: "A friend" }));
	expect(post).toHaveBeenCalledExactlyOnceWith("/api/heard-of", { place: "friend" });
	expect(screen.getByRole("status")).toHaveTextContent("Thank you");

	cleanup();
	render(<HeardOf />);
	expect(question()).toBeNull();
});

it("sends nothing on Skip", () => {
	render(<HeardOf />);
	fireEvent.click(screen.getByRole("button", { name: "Skip" }));
	expect(question()).toBeNull();
	expect(post).not.toHaveBeenCalled();
});

it("stays away on somebody's own copy, and where the browser asks not to be tracked", () => {
	config.apiBaseUrl = "";
	render(<HeardOf />);
	expect(question()).toBeNull();

	cleanup();
	config.apiBaseUrl = "https://api.example";
	vi.stubGlobal("navigator", { ...navigator, globalPrivacyControl: true });
	render(<HeardOf />);
	expect(question()).toBeNull();
});
