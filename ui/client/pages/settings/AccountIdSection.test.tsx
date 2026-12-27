/** A copy somebody runs has another operator, so it must not send its people to this one. */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CONTACT_EMAIL, config } from "@/shared/config";
import { AccountIdSection } from "./AccountIdSection";

vi.mock("@/shared/session", () => ({ sessionAccountId: () => "u-42" }));

const { docsUrl } = config;
afterEach(() => {
	cleanup();
	config.docsUrl = docsUrl;
});

it("says where to write to delete an account, on lifepete.com alone", () => {
	config.docsUrl = "https://lifepete.com/docs";
	render(<AccountIdSection />);
	expect(screen.getByRole("link", { name: CONTACT_EMAIL })).toBeInTheDocument();

	cleanup();
	config.docsUrl = "";
	render(<AccountIdSection />);
	expect(screen.getByText("u-42")).toBeInTheDocument();
	expect(screen.queryByRole("link")).not.toBeInTheDocument();
});
