import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { CommandPalette } from "./command-palette";

afterEach(cleanup);

const items = ["Go to Plan", "Go to Coach", "Log a past session"].map((label) => ({
	id: label,
	label,
	action: vi.fn(),
}));

it("starts empty again after a command was run and its opener closed it", async () => {
	const palette = (open: boolean) => <CommandPalette open={open} onClose={vi.fn()} items={items} />;
	const { rerender } = render(palette(true));
	await userEvent.type(screen.getByRole("textbox"), "log a past");
	await userEvent.keyboard("{Enter}");
	expect(items[2].action).toHaveBeenCalledOnce();
	rerender(palette(false));
	rerender(palette(true));
	expect(screen.getByRole("textbox")).toHaveValue("");
});

it("marks the first of the results that were typed for, wherever the pointer was", async () => {
	render(<CommandPalette open onClose={vi.fn()} items={items} />);
	await userEvent.hover(screen.getByRole("button", { name: "Log a past session" }));
	await userEvent.type(screen.getByRole("textbox"), "plan");
	await userEvent.keyboard("{Enter}");
	expect(items[0].action).toHaveBeenCalledOnce();
});
