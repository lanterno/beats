/**
 * ConnectBrowserPage — `/connect-browser`, which the browser extension opens in a
 * window of its own to be connected (docs/browser-extension.md, decision 4). The
 * click makes a pairing code and sends the window to the extension with it, in
 * place of the person carrying it over. The code goes behind the `#`, so that no
 * server is sent it if the browser should open the address after all.
 */
import { useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useAuth, useFreshSignIn } from "@/features/auth";
import { describeError, post } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { useInView } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { isTheExtension } from "./extension";

const TITLE =
	"font-heading text-[19px] leading-snug font-extrabold tracking-[-0.01em] text-foreground";
const LEAD = "text-[12.5px] leading-normal text-muted-foreground break-words";

export default function ConnectBrowserPage() {
	const [query] = useSearchParams();
	const address = query.get("redirect_uri") ?? "";
	return (
		<div className="max-w-xl mx-auto px-4 sm:px-6 py-10">
			<meta name="robots" content="noindex" />
			{isTheExtension(address) ? <Consent address={address} /> : <NotOurs />}
		</div>
	);
}

function Consent({ address }: { address: string }) {
	const { user } = useAuth();
	const { freshly, confirmDialog } = useFreshSignIn(
		"A connected browser stays connected when you sign out everywhere, so connecting one needs a recent sign-in.",
	);
	const inView = useInView();
	// Held by the ref too, which a second click cannot come before.
	const sent = useRef(false);
	const [sending, setSending] = useState(false);
	const [failure, setFailure] = useState<unknown>(null);

	const answer = (said: Record<string, string>) =>
		window.location.replace(`${address}#${new URLSearchParams(said)}`);

	const connect = async () => {
		if (sent.current) return;
		sent.current = true;
		setSending(true);
		setFailure(null);
		try {
			const made = await freshly(() => post<{ code: string }>("/api/device/pair/code"));
			if (made) return answer({ code: made.code });
		} catch (error) {
			setFailure(error);
		}
		sent.current = false;
		setSending(false);
	};

	return (
		<Panel padding="px-6 py-[22px]" className="space-y-5">
			<div className="space-y-1">
				<h1 className={TITLE}>Connect the browser extension to your {APP_NAME}?</h1>
				{user && <p className={LEAD}>You're signed in as {user.email}.</p>}
			</div>
			<p className={LEAD}>
				Its timer will run in this account. It reads your projects and the sessions of this week and
				last week, and it can add a project and start, stop, correct and delete sessions.
			</p>
			<p className={LEAD}>
				Only the extension you just pressed Connect in should be asking. If you didn't, cancel.
			</p>
			{failure !== null && (
				<p role="alert" className="text-[13px] font-bold text-destructive-ink">
					{describeError(failure, "That did not work. Try again.")}
				</p>
			)}
			<div className="space-y-2">
				<div className="flex flex-wrap gap-2">
					<Button onClick={connect} disabled={sending || !inView}>
						{sending ? "Connecting…" : "Connect"}
					</Button>
					<Button
						variant="secondary"
						onClick={() => answer({ error: "access_denied" })}
						disabled={sending}
					>
						Cancel
					</Button>
				</div>
				<p className={LEAD}>You can end it in Settings whenever you like.</p>
			</div>
			{confirmDialog}
		</Panel>
	);
}

function NotOurs() {
	return (
		<Panel role="alert" padding="px-6 py-[22px]" className="space-y-3">
			<h1 className={TITLE}>This can't be connected here</h1>
			<p className={LEAD}>
				What asked isn't an extension {APP_NAME} knows. If it is the {APP_NAME} extension, make a
				code in Settings and type it there.
			</p>
			<Link
				to="/settings?tab=daemon"
				className="inline-block text-accent-ink text-[12.5px] font-bold hover:underline underline-offset-[3px]"
			>
				Settings
			</Link>
		</Panel>
	);
}
