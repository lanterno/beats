/**
 * Making an assistant token needs a sign-in from the last ten minutes. The
 * section asks the person to confirm it's them and sends the request again,
 * once: a renewal that still leaves the API unsatisfied must not loop the
 * person through passkey prompts.
 */
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/shared/api";
import { needsFreshSignIn, withFreshSignIn } from "./freshSignIn";

const reauth = () =>
	new ApiError(403, "Sign in again to make an assistant token.", "REAUTH_REQUIRED");

describe("needsFreshSignIn", () => {
	it("is the 403 REAUTH_REQUIRED and nothing else", () => {
		expect(needsFreshSignIn(reauth())).toBe(true);
		expect(needsFreshSignIn(new ApiError(403, "Suspended", "ACCOUNT_SUSPENDED"))).toBe(false);
		expect(needsFreshSignIn(new ApiError(401, "Expired", "REAUTH_REQUIRED"))).toBe(false);
		expect(needsFreshSignIn(new Error("REAUTH_REQUIRED"))).toBe(false);
	});
});

describe("withFreshSignIn", () => {
	it("asks for nothing when the call succeeds", async () => {
		const stepUp = vi.fn();
		await expect(withFreshSignIn(async () => "made", stepUp)).resolves.toBe("made");
		expect(stepUp).not.toHaveBeenCalled();
	});

	it("throws any other refusal without asking", async () => {
		const stepUp = vi.fn();
		const limit = new ApiError(409, "Too many tokens", "MCP_TOKEN_LIMIT");
		await expect(withFreshSignIn(() => Promise.reject(limit), stepUp)).rejects.toBe(limit);
		expect(stepUp).not.toHaveBeenCalled();
	});

	it("sends the call again once the session is renewed", async () => {
		const call = vi.fn().mockRejectedValueOnce(reauth()).mockResolvedValueOnce("made");
		const stepUp = vi.fn().mockResolvedValue(true);
		await expect(withFreshSignIn(call, stepUp)).resolves.toBe("made");
		expect(stepUp).toHaveBeenCalledTimes(1);
		expect(call).toHaveBeenCalledTimes(2);
	});

	it("sends it again only once: a second refusal is thrown", async () => {
		const second = reauth();
		const call = vi.fn().mockRejectedValueOnce(reauth()).mockRejectedValueOnce(second);
		const stepUp = vi.fn().mockResolvedValue(true);
		await expect(withFreshSignIn(call, stepUp)).rejects.toBe(second);
		expect(stepUp).toHaveBeenCalledTimes(1);
		expect(call).toHaveBeenCalledTimes(2);
	});

	it("answers null and sends nothing more when the person does not renew it", async () => {
		const call = vi.fn().mockRejectedValue(reauth());
		await expect(withFreshSignIn(call, async () => false)).resolves.toBeNull();
		expect(call).toHaveBeenCalledTimes(1);
	});
});
