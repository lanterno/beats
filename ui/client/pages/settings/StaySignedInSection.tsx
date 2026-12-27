import { MonitorCheck } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { staySignedIn, useFreshSignIn, useStaysSignedIn } from "@/features/auth";
import { describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { Button, Panel } from "@/shared/ui";
import { HEADING, HEADING_ICON, LEAD } from "./styles";

/** How long this browser stays signed in (docs/account-controls.md § Staying signed in). */
export function StaySignedInSection() {
	const stays = useStaysSignedIn();
	const [busy, setBusy] = useState(false);
	const fresh = useFreshSignIn(
		"Staying signed in keeps your account open on this device, so it needs a recent sign-in.",
	);

	const change = async () => {
		setBusy(true);
		try {
			await fresh.freshly(() => staySignedIn(!stays));
		} catch (err) {
			toast.error(describeError(err, "Couldn't change how long you stay signed in."));
		} finally {
			setBusy(false);
		}
	};

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<MonitorCheck className={HEADING_ICON} />
				This device
			</h2>
			<Panel padding="p-5" className="space-y-3">
				<p className={LEAD}>
					{stays
						? `You stay signed in here until 30 days go by without opening ${APP_NAME}. If you lose this device, sign out everywhere from another one.`
						: `You are signed out here an hour after ${APP_NAME} was last open. On a device that only you use, you can stay signed in for 30 days after each visit.`}
				</p>
				<Button variant="secondary" size="sm" onClick={() => void change()} disabled={busy}>
					{stays ? "Stop staying signed in" : "Stay signed in"}
				</Button>
			</Panel>
			{fresh.confirmDialog}
		</section>
	);
}
