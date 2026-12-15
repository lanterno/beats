/**
 * The three things that can be let into an account, in the one shape the notice
 * reads: each says "{what} {name} {how} on {date}."
 */
import {
	type AccessKind,
	type CredentialInfo,
	type LinkedIdentity,
	signsIn,
} from "@/features/auth";
import type { ApiMcpToken } from "@/shared/api";
import { parseUtcIso } from "@/shared/lib";

export interface Access {
	kind: AccessKind;
	/** What the browser remembers it by. */
	id: string;
	at: string;
	what: string;
	/** Chosen by whoever added it, or by the provider: text to show, and nothing to rely on. */
	name: string | null;
	how: string;
	/** Whether the person could get in by it, were it the last: an assistant is no such way. */
	signsIn: boolean;
}

export const addedAt = (access: Access) => parseUtcIso(access.at).getTime();

/** The site vouches for the assistant as its name does not, so it is in `how`, never cut. */
export function fromAssistant(a: ApiMcpToken): Access {
	const signedIn = a.connected_by === "sign_in";
	const how = !signedIn
		? "was connected with a token"
		: a.client_domain
			? `from ${a.client_domain} was connected`
			: "was connected by signing in";
	return {
		kind: "assistant",
		id: a.id,
		at: a.created_at,
		what: "Assistant",
		name: a.name,
		how,
		signsIn: false,
	};
}

/**
 * Known by when it was added, which the server sets: its credential id is chosen
 * by whoever adds it, and could be that of one the person had.
 */
export function fromPasskey(p: CredentialInfo): Access {
	const what = p.device_name ? "Passkey" : "A passkey with no name";
	return {
		kind: "passkey",
		id: p.created_at,
		at: p.created_at,
		what,
		name: p.device_name,
		how: "was added",
		signsIn: true,
	};
}

/**
 * A linked sign-in has no id. The moment it was linked stands in for one: it
 * never changes, where the provider's id does if an operator renames it, and
 * another account linked in its place has a moment of its own.
 */
export function fromLink(i: LinkedIdentity): Access {
	return {
		kind: "link",
		id: i.linked_at,
		at: i.linked_at,
		what: `${i.provider_name} sign-in`,
		name: i.email || i.name,
		how: "was linked",
		signsIn: signsIn(i),
	};
}
