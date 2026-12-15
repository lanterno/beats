import { Bot } from "lucide-react";
import { Link } from "react-router";
import type { ApiMcpToken } from "@/shared/api";
import { formatDate } from "@/shared/lib";
import { sessionAccountId } from "@/shared/session";
import { Button, Panel } from "@/shared/ui";
import { useNewAssistants } from "./useNewAssistants";

/**
 * Says that an assistant was connected to the account, until the person says it
 * was them or revokes it. Somebody who got hold of a session soon after its
 * sign-in could connect one that reads the person's hours for a year, and the API
 * sends no email (docs/organisations.md, decision 11), so the app is where they
 * hear of it.
 *
 * One let in from this browser is said too: it appears only once the assistant
 * has finished on its side (docs/mcp.md, decision 91), so nothing here can tell
 * it from a stranger's of the same name.
 */
export function NewAssistantNotice() {
	const account = sessionAccountId();
	return account ? <Notice key={account} account={account} /> : null;
}

/**
 * It floats, so nothing moves under the pointer as it comes, and `data-open` has
 * the shell leave room under the page, so that nothing stays behind it. It stays
 * over panels of its own colour, so it is opaque and has a hairline round it.
 */
function Notice({ account }: { account: string }) {
	const { assistants, dismiss } = useNewAssistants(account);
	const open = assistants.length > 0;
	const several = assistants.length > 1;
	return (
		<div
			aria-live="polite"
			data-open={open || undefined}
			className="peer/notice fixed inset-x-4 bottom-4 z-50 mx-auto max-w-md lg:left-[19rem] lg:right-auto lg:mx-0"
		>
			{open && (
				<Panel
					role="region"
					aria-labelledby="new-assistants"
					padding="px-5 py-4"
					className="space-y-2.5 bg-[hsl(var(--popover))] font-body text-[13px] leading-normal text-foreground shadow-card ring-1 ring-border"
				>
					<p id="new-assistants" className="flex items-center gap-2 font-heading font-extrabold">
						<Bot className="w-4 h-4 text-muted-foreground" aria-hidden />
						{several ? `${assistants.length} new assistants` : "New assistant"} on your account
					</p>
					<ul className="max-h-32 space-y-1 overflow-y-auto">
						{assistants.map((a) => (
							<li key={a.id} className="break-words">
								<Connected assistant={a} />
							</li>
						))}
					</ul>
					<p className="text-[12.5px] text-muted-foreground">
						If {several ? "one of them" : "it"} wasn't you, revoke it, remove any passkey or linked
						sign-in you don't know, and{" "}
						<Link
							to="/settings?tab=security"
							className="rounded-full font-bold text-accent-ink underline underline-offset-[3px] focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
						>
							sign out everywhere
						</Link>
						: whoever connected it may still be signed in.
					</p>
					<div className="flex flex-wrap items-center gap-2">
						<Button variant="secondary" size="sm" onClick={dismiss}>
							{several ? "They were all me" : "It was me"}
						</Button>
						<Button variant="link" size="sm" asChild>
							<Link to="/settings?tab=integrations">Your assistants</Link>
						</Button>
					</div>
				</Panel>
			)}
		</div>
	);
}

/**
 * "Claude from claude.ai was connected on Dec 15, 2026." The name is its maker's
 * to choose, so it is cut to a line and kept from reordering what follows it;
 * the site, which vouches for it, is never cut.
 */
function Connected({ assistant }: { assistant: ApiMcpToken }) {
	const site = assistant.client_domain;
	const signedIn = assistant.connected_by === "sign_in";
	return (
		<>
			<bdi className="inline-block max-w-full truncate align-bottom font-bold">
				{assistant.name}
			</bdi>{" "}
			{signedIn && site && `from ${site} `}
			was connected {!signedIn && "with a token "}
			{signedIn && !site && "by signing in "}
			on {formatDate(assistant.created_at)}.
		</>
	);
}
