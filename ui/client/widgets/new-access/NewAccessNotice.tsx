import { Bot, DoorOpen, Fingerprint, KeyRound } from "lucide-react";
import { Link } from "react-router";
import { CONTACT_EMAIL } from "@/shared/config";
import { formatDate } from "@/shared/lib";
import { sessionAccountId } from "@/shared/session";
import { Button, Panel } from "@/shared/ui";
import type { Access } from "./access";
import { Going } from "./Going";
import { FLOATING } from "./styles";
import { useGoing } from "./useGoing";
import { useNewAccess } from "./useNewAccess";

/**
 * Says that an assistant was connected to the account, a passkey added or a
 * sign-in linked, until the person says it was them or takes it away. Somebody
 * who got hold of a session soon after its sign-in could leave any of the three
 * behind (docs/account-controls.md § Fresh sign-in), and the API sends no email
 * (docs/organisations.md, decision 11), so the app is where they hear of it.
 *
 * Before any of it, that a way in is to go: it can be kept only until it does, and
 * the two would not fit a phone together.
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
	passkey: { Icon: Fingerprint, one: "passkey", many: "passkeys" },
	link: { Icon: KeyRound, one: "linked sign-in", many: "linked sign-ins" },
};

/**
 * It floats, so nothing moves under the pointer as it comes, and `data-open` has
 * the shell leave room under the page, so that nothing stays behind it. It stays
 * over panels of its own colour, so it is opaque and has a hairline round it.
 */
function Notice({ account }: { account: string }) {
	const { added, onlyWayIn, dismiss } = useNewAccess(account);
	const { going, hide } = useGoing();
	const open = going.length > 0 || added.length > 0;
	const several = added.length > 1;
	const has = (kind: Access["kind"]) => added.some((a) => a.kind === kind);
	return (
		<div
			aria-live="polite"
			data-open={open || undefined}
			className="peer/notice fixed inset-x-4 bottom-4 z-50 mx-auto max-w-md lg:left-[19rem] lg:right-auto lg:mx-0"
		>
			{going.length > 0 && <Going going={going} hide={hide} />}
			{going.length === 0 && added.length > 0 && (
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
								<OnlyWayIn what={WORDS[onlyWayIn.kind].one} />
							</>
						) : (
							<>
								If {several ? "one of them" : "it"} wasn't you,{" "}
								{has("passkey") || has("link")
									? `${has("assistant") ? "remove or revoke" : "remove"} it first and then sign out everywhere, or whoever added it can sign straight back in.`
									: "revoke it and sign out everywhere: whoever connected it may still be signed in."}
							</>
						)}
					</p>
					<div className="flex flex-wrap items-center gap-2">
						<Button variant="secondary" size="sm" onClick={dismiss}>
							{several ? "They were all me" : "It was me"}
						</Button>
						{has("assistant") && (
							<Button variant="link" size="sm" asChild>
								<Link to="/settings?tab=integrations">Your assistants</Link>
							</Button>
						)}
						<Button variant="link" size="sm" asChild>
							<Link to="/settings?tab=security">Security settings</Link>
						</Button>
					</div>
				</Panel>
			)}
		</div>
	);
}

/**
 * Where what is new is the account's one way in, the usual advice would lock
 * the person out: whoever added it took theirs away. Nor would adding another
 * help, which is newer and so can be removed with this one. It is for a person to
 * undo.
 */
function OnlyWayIn({ what }: { what: string }) {
	return (
		<>
			If the {what} wasn't you, don't sign out: it is the only way into your account now. Write to{" "}
			<a
				href={`mailto:${CONTACT_EMAIL}`}
				className="whitespace-nowrap font-bold text-accent-ink hover:underline"
			>
				{CONTACT_EMAIL}
			</a>{" "}
			from your account's address.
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
				? `${added.length} new ways into your account`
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
