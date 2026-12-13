/**
 * Pete's nudges: a switch per kind, as the companion has (docs/pete.md,
 * *Pete speaks first: nudges*). Stored per account in this browser and off until
 * turned on; turning one on is what asks the browser for permission, and
 * when the browser says no the panel says so in words.
 */

import { Bell } from "lucide-react";
import { useId } from "react";
import {
	type NotificationAccess,
	NUDGE_SWITCHES,
	type NudgeSwitchId,
	useNudgeSwitches,
} from "@/entities/coach";
import { APP_NAME, ASSISTANT_NAME } from "@/shared/config";
import { cn } from "@/shared/lib";
import { Panel } from "@/shared/ui";
import { HEADING, HEADING_ICON, LEAD, LINKISH } from "./styles";

export function NudgesSection() {
	const { switches, access, setSwitch, askPermission } = useNudgeSwitches();
	const anyOn = Object.values(switches).some(Boolean);

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<Bell className={HEADING_ICON} />
				{ASSISTANT_NAME}'s nudges
			</h2>
			<Panel padding="px-5 py-4">
				<p className={LEAD}>
					A notification from this tab while it is open. These switches are for this browser; the
					companion app has its own.
				</p>
				<ul className="mt-2 divide-y divide-border">
					{NUDGE_SWITCHES.map((s) => (
						<NudgeSwitchRow
							key={s.id}
							id={s.id}
							title={s.title}
							description={s.description}
							on={switches[s.id]}
							onChange={setSwitch}
						/>
					))}
				</ul>
				<AccessNote access={access} anyOn={anyOn} onAsk={askPermission} />
			</Panel>
		</section>
	);
}

function NudgeSwitchRow({
	id,
	title,
	description,
	on,
	onChange,
}: {
	id: NudgeSwitchId;
	title: string;
	description: string;
	on: boolean;
	onChange: (id: NudgeSwitchId, on: boolean) => void;
}) {
	const titleId = useId();
	const descriptionId = useId();
	return (
		<li className="flex items-center gap-4 py-3">
			<div className="min-w-0 flex-1">
				<p id={titleId} className="text-[13px] font-bold text-foreground">
					{title}
				</p>
				<p id={descriptionId} className="text-[12.5px] text-muted-foreground">
					{description}
				</p>
			</div>
			<button
				type="button"
				role="switch"
				aria-checked={on}
				aria-labelledby={titleId}
				aria-describedby={descriptionId}
				onClick={() => onChange(id, !on)}
				className={cn(
					"relative inline-flex h-6 w-10 shrink-0 items-center rounded-full transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
					on ? "bg-accent" : "bg-secondary",
				)}
			>
				<span
					aria-hidden="true"
					className={cn(
						"inline-block h-5 w-5 rounded-full bg-card shadow-sm transition-transform",
						on ? "translate-x-[18px]" : "translate-x-0.5",
					)}
				/>
			</button>
		</li>
	);
}

/** What stands between a switch that is on and a notification, in words. */
function AccessNote({
	access,
	anyOn,
	onAsk,
}: {
	access: NotificationAccess;
	anyOn: boolean;
	onAsk: () => void;
}) {
	if (access === "unsupported") {
		return (
			<p className={cn(LEAD, "mt-3")}>This browser can't show notifications from a web page.</p>
		);
	}
	if (!anyOn || access === "granted") return null;
	if (access === "denied") {
		return (
			<p className="mt-3 text-[12.5px] font-medium text-destructive-ink" role="status">
				Your browser is blocking notifications from {APP_NAME}, so these won't show. Allow them in
				the site's settings, beside the address bar.
			</p>
		);
	}
	// Asked and dismissed, or never asked: the person may ask again.
	return (
		<p className={cn(LEAD, "mt-3")} role="status">
			Your browser hasn't been allowed to notify yet.{" "}
			<button type="button" className={LINKISH} onClick={onAsk}>
				Allow notifications
			</button>
		</p>
	);
}
