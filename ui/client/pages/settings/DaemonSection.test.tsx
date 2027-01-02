/**
 * The pairing code in Settings → Daemon.
 *
 * A code is worth showing only while the API will still take it. The page
 * clears it at a wall-clock deadline, and must do so even when the tab's
 * timers never got the chance to fire: a laptop that slept through the
 * deadline comes back to a hidden-then-visible tab, not to a ticking one.
 *
 * Beside the code is a QR for the companion, drawn only when the API it
 * names is one a phone could reach.
 */
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { get, post, del, toastSuccess, toastError, appConfig, reauthenticate } = vi.hoisted(() => ({
	reauthenticate: vi.fn(),
	get: vi.fn(),
	post: vi.fn(),
	del: vi.fn(),
	toastSuccess: vi.fn(),
	toastError: vi.fn(),
	appConfig: { apiBaseUrl: "", isDev: true, docsUrl: "" },
}));

vi.mock("@/shared/api", async () => {
	const actual = await vi.importActual<typeof import("@/shared/api")>("@/shared/api");
	return { ...actual, get, post, del };
});
vi.mock("@/features/auth/api/authApi", async () => {
	const actual = await vi.importActual<typeof import("@/features/auth/api/authApi")>(
		"@/features/auth/api/authApi",
	);
	return { ...actual, reauthenticate };
});
vi.mock("@/shared/config", async () => {
	const actual = await vi.importActual<typeof import("@/shared/config")>("@/shared/config");
	return { ...actual, config: appConfig };
});
vi.mock("sonner", () => ({ toast: { success: toastSuccess, error: toastError } }));

import { ApiError } from "@/shared/api";
import { DaemonSection } from "./DaemonSection";

/** Let the mocked request resolve and React commit what it set. */
async function flush() {
	await act(() => vi.advanceTimersByTimeAsync(0));
}

async function showCode() {
	render(<DaemonSection />);
	await flush();
	fireEvent.click(screen.getByRole("button", { name: "Pair new device" }));
	await flush();
	expect(screen.getByText("ABC234")).toBeInTheDocument();
}

beforeEach(() => {
	vi.clearAllMocks();
	vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "setTimeout", "Date"] });
	get.mockResolvedValue([]);
	post.mockResolvedValue({ code: "ABC234", expires_in_seconds: 300 });
	// The dev server's API, which is loopback: no QR unless a test says so.
	appConfig.apiBaseUrl = "http://localhost:7999";
	appConfig.docsUrl = "";
});

afterEach(() => {
	cleanup();
	vi.useRealTimers();
});

describe("DaemonSection pairing code", () => {
	it("clears the code at its deadline and offers a new one", async () => {
		await showCode();

		await act(() => vi.advanceTimersByTimeAsync(299_000));
		expect(screen.getByText("ABC234")).toBeInTheDocument();

		await act(() => vi.advanceTimersByTimeAsync(1_000));
		expect(screen.queryByText("ABC234")).not.toBeInTheDocument();
		expect(screen.getByRole("button", { name: "Pair new device" })).toBeInTheDocument();
	});

	it("clears a code that expired while the tab slept, when the tab comes back", async () => {
		await showCode();

		// The clock moves past the deadline but no timer fires, as when the
		// machine sleeps or the browser throttles a hidden tab.
		vi.setSystemTime(Date.now() + 301_000);
		act(() => {
			document.dispatchEvent(new Event("visibilitychange"));
		});

		expect(screen.queryByText("ABC234")).not.toBeInTheDocument();
	});
});

describe("DaemonSection pairing code from an older sign-in", () => {
	beforeEach(() => {
		post.mockRejectedValueOnce(
			new ApiError(403, "Sign in again to pair a device.", "REAUTH_REQUIRED"),
		);
	});

	async function askedToConfirm() {
		render(<DaemonSection />);
		await flush();
		fireEvent.click(screen.getByRole("button", { name: "Pair new device" }));
		await flush();
		expect(screen.getByRole("dialog")).toHaveAccessibleName("Confirm it's you");
	}

	it("keeps the code for its whole life, however long confirming took", async () => {
		await askedToConfirm();
		await act(() => vi.advanceTimersByTimeAsync(120_000));
		fireEvent.click(screen.getByRole("button", { name: "Use my passkey" }));
		await flush();

		expect(reauthenticate).toHaveBeenCalledTimes(1);
		await act(() => vi.advanceTimersByTimeAsync(299_000));
		expect(screen.getByText("ABC234")).toBeInTheDocument();
	});

	it("leaves the button as it was when they decline", async () => {
		await askedToConfirm();
		fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
		await flush();

		expect(screen.getByRole("button", { name: "Pair new device" })).toBeEnabled();
		expect(post).toHaveBeenCalledTimes(1);
		expect(toastError).not.toHaveBeenCalled();
	});
});

describe("DaemonSection for the daemon", () => {
	it("copies the line that pairs with this page's server", async () => {
		const writeText = vi.fn().mockResolvedValue(undefined);
		vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
		await showCode();
		fireEvent.click(screen.getByRole("button", { name: "Copy the line to pair" }));
		await flush();
		expect(writeText).toHaveBeenCalledWith(
			`beatsd pair ABC234 --server http://localhost:7999 --web ${window.location.origin}`,
		);
		vi.unstubAllGlobals();
	});

	it("says which app a device is, where it is known", async () => {
		const device = { device_name: "mac", created_at: "2026-12-24T09:00:00Z", last_seen: null };
		get.mockResolvedValue([
			{ ...device, device_id: "1", app: "browser_extension" },
			{ ...device, device_id: "2", app: null },
			{ ...device, device_id: "3", app: "toaster" },
		]);
		render(<DaemonSection />);
		await flush();
		expect(screen.getAllByText("mac")).toHaveLength(3);
		expect(screen.getByText("browser extension")).toBeInTheDocument();
		expect(screen.queryByText("toaster")).not.toBeInTheDocument();
	});
});

describe("DaemonSection for the browser extension", () => {
	it("names the stores' extension on lifepete.com alone, the one server it talks to", async () => {
		render(<DaemonSection />);
		await flush();
		expect(screen.queryByText(/Chrome and Firefox/)).not.toBeInTheDocument();
		cleanup();

		appConfig.docsUrl = "/docs";
		render(<DaemonSection />);
		await flush();
		expect(screen.getByRole("link", { name: "timer for Chrome and Firefox" })).toHaveAttribute(
			"href",
			"/docs/browser-timer.html",
		);
	});
});

describe("DaemonSection pairing QR", () => {
	it("draws the QR beside the code when the API is one a phone can reach", async () => {
		appConfig.apiBaseUrl = "https://api.lifepete.com";
		await showCode();

		expect(screen.getByTitle("Pairing QR code")).toBeInTheDocument();
		expect(screen.getByText("Points at https://api.lifepete.com")).toBeInTheDocument();
	});

	it("draws no QR for a loopback API, which would send the phone to itself", async () => {
		await showCode();

		expect(screen.queryByTitle("Pairing QR code")).not.toBeInTheDocument();
		expect(screen.getByText(/Your phone can't reach localhost:7999/)).toBeInTheDocument();
	});
});
