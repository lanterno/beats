/**
 * What can be added to an account and stays, in the one shape the notice reads: each says "{what} {name} {how} on {date}."
 */
import type {
	AccessKind,
	AddressInfo,
	CredentialInfo,
	LinkedIdentity,
	SecondFactorInfo,
	WayIn,
} from "@/features/auth";
import type { ApiKey, ApiMcpToken } from "@/shared/api";
import { formatDate, parseUtcIso } from "@/shared/lib";

export interface Access {
	kind: AccessKind;
	/** What the browser remembers it by. */
	id: string;
	at: string;
	what: string;
	/** Chosen by whoever added it, or by the provider: text to show, and nothing to rely on. */
	name: string | null;
	how: string;
	/** Which way into the account it is. An assistant or a key is none, nor is the app, nor an address
	 * that signs nobody in. */
	way?: Pick<WayIn, "kind" | "id">;
	/** Another that is said with it, known by this. */
	also?: string;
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
	};
}

export function fromKey(k: ApiKey): Access {
	return {
		kind: "key",
		id: k.id,
		at: k.created_at,
		what: "API key",
		name: k.name,
		how: "was made",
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
		way: { kind: "passkey", id: p.id },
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
		way: { kind: "provider", id: i.provider },
	};
}

/**
 * One that was confirmed: what is only typed is nobody's yet. That it was let sign in is
 * another thing, with a moment of its own, so that it is news to a browser which knew
 * the address.
 */
export function fromAddress(a: AddressInfo): Access[] {
	if (!a.proved_at) return [];
	const address = { kind: "address", what: "Email address", name: a.address } as const;
	const confirmed = { ...address, id: a.proved_at, at: a.proved_at, how: "was confirmed" };
	if (!a.signs_in_since) return [confirmed];
	const signsIn = {
		...address,
		id: a.signs_in_since,
		at: a.signs_in_since,
		how: "was allowed to sign you in",
		way: { kind: "address", id: a.address } as const,
	};
	// Made or added by signing in with it, which is both at once.
	return a.signs_in_since === a.proved_at ? [{ ...signsIn, how: BOTH }] : [signsIn, confirmed];
}

const BOTH = "was confirmed and allowed to sign you in";

/** Where an address is new and may sign in as well, that is one thing to say. */
export function saidOnce(added: readonly Access[]): Access[] {
	const opens = (a: Access) => a.kind === "address" && a.way !== undefined;
	return added.flatMap((a) => {
		if (a.kind !== "address") return [a];
		const other = added.find((b) => b !== a && b.kind === "address" && b.name === a.name);
		if (!other) return [a];
		if (!opens(a)) return [];
		const day = formatDate(other.at);
		const how =
			day === formatDate(a.at) ? BOTH : `was confirmed on ${day} and allowed to sign you in`;
		return [{ ...a, how, also: other.id }];
	});
}

/** The authenticator app, known by when it was turned on: turned on anew, it is another. */
export function fromApp({ on_since }: SecondFactorInfo): Access[] {
	if (!on_since) return [];
	return [
		{
			kind: "app",
			id: on_since,
			at: on_since,
			what: "An authenticator app",
			name: null,
			how: "was turned on",
		},
	];
}
