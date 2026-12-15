import { beforeEach, describe, expect, it, vi } from "vitest";
import { clearSessionToken, setSessionToken } from "@/features/auth/stores/authStore";
import { queryClient } from "./providers";
import { wireSession } from "./session";

const PROJECTS = ["projects"];

function tokenOf(account: string): string {
	const exp = Math.floor(Date.now() / 1000) + 3600;
	return `h.${btoa(JSON.stringify({ sub: account, exp }))}.s`;
}

describe("the query cache across sign-ins in one tab", () => {
	beforeEach(() => {
		vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
		clearSessionToken();
		queryClient.clear();
	});

	// Once: it subscribes for the life of the page.
	wireSession();

	it("keeps nothing of the last person for the next", () => {
		setSessionToken(tokenOf("alice"));
		queryClient.setQueryData(PROJECTS, ["Alice's"]);
		clearSessionToken();
		setSessionToken(tokenOf("bob"));
		expect(queryClient.getQueryData(PROJECTS)).toBeUndefined();
	});

	it("keeps it for the same person, whose token is renewed as they work", () => {
		setSessionToken(tokenOf("alice"));
		queryClient.setQueryData(PROJECTS, ["Alice's"]);
		setSessionToken(tokenOf("alice"));
		expect(queryClient.getQueryData(PROJECTS)).toEqual(["Alice's"]);
	});
});
