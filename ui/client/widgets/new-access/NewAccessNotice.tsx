import { Bot, DoorOpen, FileCode, Fingerprint, KeyRound, Mail, Smartphone } from "lucide-react";
import { Link, useLocation } from "react-router";
import { CONTACT_EMAIL } from "@/shared/config";
import { formatDate } from "@/shared/lib";
import { sessionAccountId } from "@/shared/session";
import { Button, Panel } from "@/shared/ui";
import type { Access } from "./access";
import { ConfirmOffer } from "./ConfirmOffer";
import { Going } from "./Going";
import { FLOATING } from "./styles";
import { useConfirmOffer } from "./useConfirmOffer";
import { useGoing } from "./useGoing";
import { useNewAccess } from "./useNewAccess";

/**
 * Says that an assistant was connected to the account, an API key made, a passkey added, a sign-in
 * linked, an address confirmed or an authenticator app turned on, until the person says it was them or takes it
 * away. Somebody who got hold of a session soon after its sign-in could leave any of
 * them behind (docs/account-controls.md § Fresh sign-in), and not every account has
 * an address to be written to at, so the app is where they hear of it.
 *
 * Before any of it, that a way in or the app is to go: it can be kept only until it does, and
 * the two would not fit a phone together. After it, that the
 * app was turned off, and only when there is nothing to warn of, the offer to confirm the address the account was made with.
 *
 * A passkey, a linked sign-in or a token made in this browser is not said in it.
 * An assistant that signed in is, though let in from here: it appears only once
 * it has finished on its side (docs/mcp.md, decision 91), so nothing here can
 * tell it from a stranger's of the same name.
 */
export function NewAccessNotice() {
	const account = sessionAccountId();
	return account ? <Notice key={account} account={account} /> : null;
}

const WORDS = {
	assistant: { Icon: Bot, one: "assistant", many: "assistants" },
	key: { Icon: FileCode, one: "API key", many: "API keys" },
	passkey: { Icon: Fingerprint, one: "passkey", many: "passkeys" },
	link: { Icon: KeyRound, one: "linked sign-in", many: "linked sign-ins" },
	address: { Icon: Mail, one: "email address", many: "email addresses" },
	app: { Icon: Smartphone, one: "authenticator app", many: "authenticator apps" },
};

/**
 * It floats, so nothing moves under the pointer as it comes, and `data-open` has
 * the shell leave room under the page, so that nothing stays behind it. It stays
 * over panels of its own colour, so it is opaque and has a hairline round it.
 */
function Notice({ account }: { account: string }) {
	const { added, appOff, read, onlyWayIn, dismiss } = useNewAccess(account);
	const { going, appGoesAt, hide } = useGoing();
	const leaving = going.length > 0 || appGoesAt !== null;
	const warning = leaving || added.length > 0 || appOff;
	const offer = useConfirmOffer(account);
	const { pathname, search } = useLocation();
	// Where it would send them, over the list it would send them to.
	const there = pathname === "/settings" && new URLSearchParams(search).get("tab") === "security";
	// Not before everything was read: a warning would take its place under the pointer.
	const offered = read && !warning && !there ? offer.address : null;
	const open = warning || offered !== null;
	const several = added.length > 1;
	const has = (kind: Access["kind"]) => added.some((a) => a.kind === kind);
	return (
		<div
			aria-live="polite"
			data-open={open || undefined}
			className="peer/notice fixed inset-x-4 bottom-4 z-50 mx-auto max-w-md lg:left-[19rem] lg:right-auto lg:mx-0"
		>
			{leaving && <Going going={going} appGoesAt={appGoesAt} hide={hide} />}
			{!leaving && added.length > 0 && (
				<Panel role="region" aria-labelledby="new-access" padding="px-5 py-4" className={FLOATING}>
					<Title added={added} />
					<ul className="max-h-32 space-y-1 overflow-y-auto">
						{added.map((a) => (
							<li key={`${a.kind} ${a.id}`} className="break-words">
								<Added access={a} />
							</li>
						))}
					</ul>
					<p className="text-[12.5px] text-muted-foreground">
						{onlyWayIn ? (
							<>
								{has("assistant") && "If an assistant wasn't you, revoke it. "}
								{has("key") && "If an API key wasn't you, revoke it. "}
								{added.some((a) => a.kind === "address" && a !== onlyWayIn) &&
									`If ${onlyWayIn.kind === "address" ? "another" : "an"} email address wasn't you, remove it. `}
								{has("app") && "If the authenticator app wasn't you, turn it off. "}
								<OnlyWayIn way={onlyWayIn} />
							</>
						) : (
							whatToDo(added)
						)}
					</p>
					<div className="flex flex-wrap items-center gap-2">
						<Button variant="secondary" size="sm" onClick={dismiss}>
							{several ? "They were all me" : "It was me"}
						</Button>
						{(has("assistant") || has("key")) && (
							<Button variant="link" size="sm" asChild>
								<Link to="/settings?tab=integrations">
									{has("assistant") ? "Your assistants" : "Your API keys"}
								</Link>
							</Button>
						)}
						<Button variant="link" size="sm" asChild>
							<Link to="/settings?tab=security">Security settings</Link>
						</Button>
					</div>
				</Panel>
			)}
			{!leaving && added.length === 0 && appOff && <AppOff dismiss={dismiss} />}
			{offered !== null && <ConfirmOffer address={offered} answer={offer.answer} />}
		</div>
	);
}

/** "If it wasn't you, …": a way in outlives signing out, so it is removed first. */
function whatToDo(added: Access[]): string {
	const several = added.length > 1;
	const has = (kind: Access["kind"]) => added.some((a) => a.kind === kind);
	// Signed out, they would be asked for the code of an app that is not theirs. Beside
	// something else it is named, or somebody would turn their own off for a stranger's passkey.
	if (has("app")) {
		return several
			? "If the authenticator app wasn't you, turn it off first, or signing in would ask for its code. Remove or revoke whatever else wasn't you, then sign out everywhere."
			: "If it wasn't you, turn it off first, or signing in would ask for its code. Then sign out everywhere: whoever turned it on may still be signed in.";
	}
	return `If ${several ? "one of them" : "it"} wasn't you, ${removeIt(added, has)}`;
}

function removeIt(added: Access[], has: (kind: Access["kind"]) => boolean): string {
	const remove = has("assistant") || has("key") ? "remove or revoke" : "remove";
	if (added.some((a) => a.way)) {
		const opens = added.some((a) => a.kind === "address" && a.way);
		// It can't be removed before, and once it is stopped it could be forgotten there.
		if (opens && added.length === 1) {
			return "stop it signing you in, remove the address, and then sign out everywhere, or whoever added it can sign straight back in.";
		}
		const first = opens ? " An email address has to stop signing you in before it is removed." : "";
		return `${remove} it first and then sign out everywhere, or whoever added it can sign straight back in.${first}`;
	}
	if (has("address")) {
		return `${remove} it and sign out everywhere: whoever added it may still be signed in.`;
	}
	return `revoke it and sign out everywhere: whoever ${has("assistant") ? "connected" : "made"} it may still be signed in.`;
}

/** Nothing here can tell who did it, so it is said to whoever this browser is. */
function AppOff({ dismiss }: { dismiss: () => void }) {
	return (
		<Panel role="region" aria-labelledby="app-off" padding="px-5 py-4" className={FLOATING}>
			<p id="app-off" className="flex items-center gap-2 font-heading font-extrabold">
				<Smartphone className="w-4 h-4 text-muted-foreground" aria-hidden />
				Your authenticator app was turned off
			</p>
			<p className="text-[12.5px] text-muted-foreground">
				Signing in without a passkey no longer asks for a code. If it wasn't you, remove what you
				didn't add yourself, sign out everywhere, and set the app up again.
			</p>
			<div className="flex flex-wrap items-center gap-2">
				<Button variant="secondary" size="sm" onClick={dismiss}>
					It was me
				</Button>
				<Button variant="link" size="sm" asChild>
					<Link to="/settings?tab=security">Security settings</Link>
				</Button>
			</div>
		</Panel>
	);
}

/**
 * Where what is new is the account's one way in, the usual advice would lock
 * the person out: whoever added it took theirs away. Nor would adding another
 * help, which is newer and so can be removed with this one. It is for a person to
 * undo.
 */
function OnlyWayIn({ way }: { way: Access }) {
	return (
		<>
			If{" "}
			{way.kind === "address" ? (
				// By name, since others may be listed with it.
				<bdi className="break-all">{way.name}</bdi>
			) : (
				`the ${WORDS[way.kind].one}`
			)}{" "}
			wasn't you, don't sign out: it is the only way into your account now. Write to{" "}
			<a
				href={`mailto:${CONTACT_EMAIL}`}
				className="whitespace-nowrap font-bold text-accent-ink hover:underline"
			>
				{CONTACT_EMAIL}
			</a>{" "}
			with your account's id, which Security settings shows.
		</>
	);
}

/** "New passkey on your account", or how many, since the list under it scrolls. */
function Title({ added }: { added: Access[] }) {
	const [{ kind }] = added;
	const mixed = added.some((a) => a.kind !== kind);
	const { Icon, one, many } = WORDS[kind];
	const Mark = mixed ? DoorOpen : Icon;
	return (
		<p id="new-access" className="flex items-center gap-2 font-heading font-extrabold">
			<Mark className="w-4 h-4 text-muted-foreground" aria-hidden />
			{mixed
				? added.some((a) => a.kind === "address" || a.kind === "app")
					? `${added.length} new things on your account`
					: `${added.length} new ways into your account`
				: `${added.length > 1 ? `${added.length} new ${many}` : `New ${one}`} on your account`}
		</p>
	);
}

/**
 * "Passkey Mac was added on Dec 15, 2026." The name is chosen by whoever added
 * it, so it is cut to a line and kept from reordering what follows it.
 */
function Added({ access }: { access: Access }) {
	return (
		<>
			{access.what}{" "}
			{access.name && (
				<>
					<bdi className="inline-block max-w-full truncate align-bottom font-bold">
						{access.name}
					</bdi>{" "}
				</>
			)}
			{access.how} on {formatDate(access.at)}.
		</>
	);
}
