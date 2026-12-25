/**
 * Signing out everywhere revokes the account's assistant tokens unless the
 * person keeps them (docs/account-controls.md): the box starts unticked, so the
 * safe answer is the one sent when nobody reads it. Nothing is sent until the
 * question is answered yes.
 */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

const navigate = vi.fn();
vi.mock("react-router", async () => {
	const actual = await vi.importActual<typeof import("react-router")>("react-router");
	return { ...actual, useNavigate: () => navigate };
});

const { signOutEverywhere } = vi.hoisted(() => ({ signOutEverywhere: vi.fn() }));
vi.mock("@/features/auth", () => ({ signOutEverywhere }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

import { SignOutEverywhereSection } from "./SignOutEverywhereSection";

afterEach(() => {
	cleanup();
	vi.clearAllMocks();
});

function renderSection() {
	render(
		<MemoryRouter>
			<SignOutEverywhereSection />
		</MemoryRouter>,
	);
}

async function signOutAndConfirm() {
	fireEvent.click(screen.getByRole("button", { name: "Sign out everywhere" }));
	const dialog = await screen.findByRole("dialog");
	fireEvent.click(
		Array.from(dialog.querySelectorAll("button")).find(
			(b) => b.textContent === "Sign out everywhere",
		) as HTMLButtonElement,
	);
}

describe("SignOutEverywhereSection", () => {
	it("revokes the assistants unless the box is ticked, then leaves", async () => {
		signOutEverywhere.mockResolvedValue(2);
		renderSection();
		await signOutAndConfirm();
		await waitFor(() => expect(signOutEverywhere).toHaveBeenCalledWith(false));
		await waitFor(() => expect(navigate).toHaveBeenCalledWith("/sign-in"));
	});

	it("keeps them when the person ticks the box", async () => {
		signOutEverywhere.mockResolvedValue(0);
		renderSection();
		fireEvent.click(screen.getByRole("checkbox", { name: "Keep my assistants and API keys" }));
		await signOutAndConfirm();
		await waitFor(() => expect(signOutEverywhere).toHaveBeenCalledWith(true));
	});

	it("sends nothing when the question is answered no", async () => {
		renderSection();
		fireEvent.click(screen.getByRole("button", { name: "Sign out everywhere" }));
		const dialog = await screen.findByRole("dialog");
		fireEvent.click(
			Array.from(dialog.querySelectorAll("button")).find(
				(b) => b.textContent === "Cancel",
			) as HTMLButtonElement,
		);
		await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
		expect(signOutEverywhere).not.toHaveBeenCalled();
		expect(navigate).not.toHaveBeenCalled();
	});

	it("stays signed in, and says so, when the API refuses", async () => {
		signOutEverywhere.mockRejectedValue(new Error("Too many requests"));
		renderSection();
		await signOutAndConfirm();
		const { toast } = await import("sonner");
		await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Too many requests"));
		expect(navigate).not.toHaveBeenCalled();
	});
});
