/**
 * The panel and the button speak of the same rows: what is listed is what is
 * stored, what is deleted is all of it, and what is said went by the API's count.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { get, del, toastSuccess, toastError } = vi.hoisted(() => ({
	get: vi.fn(),
	del: vi.fn(),
	toastSuccess: vi.fn(),
	toastError: vi.fn(),
}));
vi.mock("sonner", () => ({ toast: { success: toastSuccess, error: toastError } }));
vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, del };
});

import { DaemonPrivacySection, whatWent } from "./DaemonPrivacySection";

const reading = (bundle: string, repo: string | null = null) => ({
	id: `${Math.random()}`,
	window_start: "2026-12-22T09:00:00+00:00",
	window_end: "2026-12-22T09:01:00+00:00",
	flow_score: 0.5,
	cadence_score: 0.5,
	coherence_score: 0.5,
	category_fit_score: 0.5,
	idle_fraction: 0,
	dominant_bundle_id: bundle,
	dominant_category: "coding",
	context_switches: 0,
	active_project_id: null,
	editor_repo: repo,
	editor_branch: null,
	editor_language: null,
});

let stored: object[];

function show() {
	const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
	render(
		<QueryClientProvider client={client}>
			<DaemonPrivacySection />
		</QueryClientProvider>,
	);
}

beforeEach(() => {
	vi.clearAllMocks();
	stored = [
		reading("com.microsoft.VSCode", "/home/ana/work/kite"),
		reading("com.microsoft.VSCode", "/home/ana/work/kite"),
		reading("com.spotify.client"),
	];
	get.mockImplementation(async (path: string) => {
		if (!path.startsWith("/api/signals/flow-windows?")) throw new Error(path);
		return stored;
	});
	del.mockImplementation(async () => {
		const deleted_windows = stored.length;
		stored = [];
		return { deleted_windows, deleted_suggestions: 1, deleted_summaries: 0 };
	});
});

afterEach(cleanup);

const ask = async () => {
	fireEvent.click(screen.getByRole("button", { name: "Delete all signals" }));
	return screen.findByRole("dialog");
};
const agree = () => fireEvent.click(screen.getByRole("button", { name: "Delete everything" }));

describe("what the daemon sent", () => {
	it("lists the readings that are stored, with the folders in them", async () => {
		show();
		expect((await screen.findByText("VS Code")).nextSibling).toHaveTextContent("2");
		expect(screen.getByText("Spotify").nextSibling).toHaveTextContent("1");
		expect(screen.getByText(/3 readings in all/)).toHaveTextContent("/home/ana/work/kite");
	});

	it("deletes them once confirmed, says how many went, and then lists none", async () => {
		show();
		await screen.findByText("VS Code");
		expect(await ask()).toHaveTextContent(/not only the last 24 hours, and can't be undone/);
		expect(del).not.toHaveBeenCalled();

		agree();
		expect(await screen.findByText(/Nothing from the daemon is stored/)).toBeInTheDocument();
		expect(del).toHaveBeenCalledExactlyOnceWith("/api/signals/all");
		expect(toastSuccess).toHaveBeenCalledExactlyOnceWith("Deleted 3 readings and 1 timer offer");
		expect(screen.queryByText("VS Code")).not.toBeInTheDocument();
	});

	it("deletes nothing when the answer is no", async () => {
		show();
		await screen.findByText("VS Code");
		await ask();
		fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
		await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
		expect(del).not.toHaveBeenCalled();
	});

	// The web app and the API are deployed apart, so this page can meet an older
	// one, which does not count the readings.
	it("does not say they are gone when the API did not say so", async () => {
		del.mockImplementationOnce(async () => ({ deleted_summaries: 0 }));
		show();
		await screen.findByText("VS Code");
		await ask();
		agree();
		await waitFor(() => expect(toastError).toHaveBeenCalledOnce());
		expect(toastError.mock.calls[0][0]).toMatch(/Your readings are still there/);
		expect(toastSuccess).not.toHaveBeenCalled();
		expect(screen.getByText("VS Code")).toBeInTheDocument();
	});

	it("shows what a daemon paired just now has sent, a minute later", async () => {
		vi.useFakeTimers({ shouldAdvanceTime: true });
		try {
			const sent = stored;
			stored = [];
			show();
			expect(await screen.findByText(/Nothing from the daemon is stored/)).toBeInTheDocument();
			stored = sent;
			await vi.advanceTimersByTimeAsync(61_000);
			expect(await screen.findByText("VS Code")).toBeInTheDocument();
		} finally {
			vi.useRealTimers();
		}
	});

	it("says it can't be read rather than that there is nothing", async () => {
		get.mockRejectedValueOnce(new Error("no answer"));
		show();
		expect(await screen.findByText(/can't be read right now/)).toBeInTheDocument();
		expect(screen.queryByText(/Nothing from the daemon/)).not.toBeInTheDocument();

		fireEvent.click(screen.getByRole("button", { name: "Try again" }));
		expect(await screen.findByText("VS Code")).toBeInTheDocument();
	});

	it("keeps the readings on the page when the delete is refused", async () => {
		del.mockRejectedValueOnce(new Error("no answer"));
		show();
		await screen.findByText("VS Code");
		await ask();
		agree();
		await waitFor(() => expect(toastError).toHaveBeenCalledOnce());
		expect(toastSuccess).not.toHaveBeenCalled();
		expect(screen.getByText("VS Code")).toBeInTheDocument();
	});
});

describe("whatWent", () => {
	const gone = (deleted_windows: number, deleted_suggestions = 0, deleted_summaries = 0) =>
		whatWent({ deleted_windows, deleted_suggestions, deleted_summaries });

	it("counts what the API says went, and says so when that is nothing", () => {
		expect(gone(1)).toBe("Deleted 1 reading");
		expect(gone(4, 2)).toBe("Deleted 4 readings and 2 timer offers");
		expect(gone(0, 1)).toBe("Deleted 1 timer offer");
		expect(gone(0, 0, 3)).toBe("Deleted 3 readings");
		expect(gone(0)).toBe("There was nothing to delete");
	});
});
