import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

vi.mock("@/entities/project", () => ({ useProjects: () => ({ data: [] }) }));
vi.mock("./CalendarSection", () => ({ CalendarSection: () => <p>calendar</p> }));
for (const [file, name] of [
	["./ApiKeysSection", "ApiKeysSection"],
	["./AssistantsSection", "AssistantsSection"],
	["./ClosedServiceSection", "ClosedServiceSection"],
	["./GitHubSection", "GitHubSection"],
	["./GoogleHealthSection", "GoogleHealthSection"],
	["./WebhooksSection", "WebhooksSection"],
])
	vi.doMock(file, () => ({ [name]: () => null }));

const { default: Settings } = await import("./Settings");

afterEach(cleanup);

function Address() {
	return <output>{useLocation().search}</output>;
}

/** The section that takes the answer is only drawn while its tab is open. */
it("opens Integrations when a service sends the browser back, and drops its code", async () => {
	render(
		<QueryClientProvider client={new QueryClient()}>
			<MemoryRouter initialEntries={["/settings?calendar=callback&code=c&state=s"]}>
				<Settings />
				<Address />
			</MemoryRouter>
		</QueryClientProvider>,
	);
	expect(screen.getByText("calendar")).toBeInTheDocument();
	await userEvent.click(screen.getByRole("tab", { name: "Appearance" }));
	expect(screen.getByRole("status")).toHaveTextContent("?tab=appearance");
});
