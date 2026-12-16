import { beforeEach, expect, it } from "vitest";
import { rememberReturnTo, takeReturnTo } from "@/shared/lib";
import { comeBackHere } from "./comeBackHere";

beforeEach(() => sessionStorage.clear());

it("does not come back to a page left for a provider that was never reached", async () => {
	rememberReturnTo("/connect-assistant?client_id=x");
	// The page whose address is not kept, being where a sign-in goes anyway.
	window.history.replaceState({}, "", "/app");
	await comeBackHere(async () => {});
	expect(takeReturnTo()).toBeNull();
});

it("keeps nothing where the provider can't be reached", async () => {
	window.history.replaceState({}, "", "/settings?tab=security");
	const down = new Error("down");
	await expect(comeBackHere(() => Promise.reject(down))).rejects.toBe(down);
	expect(takeReturnTo()).toBeNull();
});
