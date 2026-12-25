import { LogOut } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { signOutEverywhere } from "@/features/auth";
import { describeError } from "@/shared/api";
import { Button, Panel, useConfirm } from "@/shared/ui";
import { HEADING, HEADING_ICON, LEAD } from "./styles";

/**
 * Ending every sign-in of the account at once, for a device lost or a session
 * that may have been taken (docs/account-controls.md). The assistants and API
 * keys go with them unless the person keeps them, since one left connected reads the same
 * hours a session does; paired devices stay paired. This session ends too,
 * so the page leaves for the start once the API has answered.
 */
export function SignOutEverywhereSection() {
	const [keepAssistants, setKeepAssistants] = useState(false);
	const [busy, setBusy] = useState(false);
	const { confirm, confirmDialog } = useConfirm();
	const navigate = useNavigate();

	const handleSignOut = async () => {
		const ok = await confirm({
			title: "Sign out everywhere?",
			detail: keepAssistants
				? "Every browser and app signed in to this account is signed out, this one included. Your assistants and API keys go on working."
				: "Every browser and app signed in to this account is signed out, this one included, and every assistant is disconnected and every API key revoked.",
			confirmLabel: "Sign out everywhere",
			tone: "danger",
		});
		if (!ok) return;
		setBusy(true);
		try {
			const revoked = await signOutEverywhere(keepAssistants);
			toast.success(
				revoked === 0
					? "Signed out everywhere."
					: `Signed out everywhere, and ${revoked === 1 ? "one assistant or API key" : `${revoked} assistants and API keys`} cut off.`,
			);
			navigate("/sign-in");
		} catch (err) {
			toast.error(describeError(err, "Failed to sign out everywhere"));
			setBusy(false);
		}
	};

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<LogOut className={HEADING_ICON} />
				Sign out everywhere
			</h2>
			<Panel padding="p-5" className="space-y-3">
				<p className={LEAD}>
					Ends every sign-in of this account, this one included, disconnects your assistants and
					revokes your API keys, unless you keep them. Devices you paired, such as the daemon or the
					wall clock, stay paired.
				</p>
				<label
					htmlFor="keep-assistants"
					className="inline-flex items-center gap-1.5 text-[12.5px] font-medium"
				>
					<input
						id="keep-assistants"
						type="checkbox"
						checked={keepAssistants}
						onChange={(event) => setKeepAssistants(event.target.checked)}
						className="w-3.5 h-3.5 rounded accent-accent"
					/>
					Keep my assistants and API keys
				</label>
				<div>
					<Button variant="secondary" size="sm" onClick={handleSignOut} disabled={busy}>
						<LogOut />
						{busy ? "Signing out..." : "Sign out everywhere"}
					</Button>
				</div>
			</Panel>
			{confirmDialog}
		</section>
	);
}
