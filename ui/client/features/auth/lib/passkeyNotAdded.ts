import { describeError } from "@/shared/api";
import { passkeyGaveUp } from "./freshSignIn";

/** Why another passkey was not put on the account. */
export function passkeyNotAdded(error: unknown): string {
	if (passkeyGaveUp(error)) return "Adding the passkey was cancelled or timed out.";
	// The browser refuses one the account has already (`addPasskey`).
	if (error instanceof Error && error.name === "InvalidStateError")
		return "This device already has a passkey for your account.";
	return describeError(error, "Failed to add a passkey");
}
