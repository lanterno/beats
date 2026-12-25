/**
 * The switches that change how the whole product behaves, and the limits on
 * everybody (docs/backoffice.md § Controls): each thrown from its own review
 * page, through the runner, and recorded in the audit like every other act.
 */

import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { get } from "@/shared/api/client";
import type { ControlState } from "@/shared/api/schema";
import { CONTROLS, type ControlName, isLimit, LIMITS, PAUSES } from "@/shared/commands";
import { minuteOf } from "@/shared/lib/format";
import { handOver } from "@/shared/lib/handover";
import { buttonClass, Chip, Failed, Loading, Panel } from "@/shared/ui";

/** What a control's row says about its state. */
export function controlState(name: string, control: ControlState | undefined): string {
	if (!control?.in_force) return isLimit(name) ? "No limit" : "Running";
	if (name === "signups" && control.value) {
		return `Slowed to ${control.value} an hour, until ${minuteOf(control.until)}`;
	}
	if (isLimit(name)) return `${control.value} ${CONTROLS[name as ControlName].unit ?? ""}`.trim();
	return `Paused until ${minuteOf(control.until)}`;
}

export interface ControlRow {
	name: ControlName;
	control: ControlState | undefined;
	/** The network a sign-up slow-down covers; null for the control for everyone. */
	network: string | null;
}

/**
 * A row per control for everyone, and under sign-ups a row per network
 * slowed on its own. A network's slow-down is a record of its own
 * (docs/backoffice.md § Controls): it never stands in for the control for
 * everyone, and is cleared on its own.
 */
export function controlRows(names: readonly ControlName[], controls: ControlState[]): ControlRow[] {
	return names.flatMap((name) => [
		{ name, control: controls.find((c) => c.name === name && !c.network), network: null },
		...controls
			.filter((c) => c.name === name && c.network && c.in_force)
			.map((c) => ({ name, control: c, network: c.network as string })),
	]);
}

/** Where a row's buttons go: a network's key is handed over, never put in the URL. */
const reviewOf = (command: string, { name, network }: ControlRow) =>
	network
		? handOver(`/review/${command}/${name}`, { network })
		: { to: `/review/${command}/${name}` };

function ControlRows({
	names,
	controls,
}: {
	names: readonly ControlName[];
	controls: ControlState[];
}) {
	return (
		<ul className="px-6 pb-3">
			{controlRows(names, controls).map((row, i) => {
				const { name, control, network } = row;
				const inForce = Boolean(control?.in_force);
				const limit = isLimit(name);
				return (
					<li
						// A network's key is no React key: nothing about it reaches the page.
						key={network ? `${name}:${i}` : name}
						className={`flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-hairline py-3 first:border-0 ${network ? "pl-6" : ""}`}
					>
						<div className="min-w-[14rem] flex-1">
							<p className="text-[15px] font-bold">
								{network ? "Sign-ups from one network" : CONTROLS[name].title}
							</p>
							<p className="text-[13px] text-ink-muted">
								{network
									? "Slowed for that network alone, until UTC midnight at the latest; everyone else signs up as usual. Which network is never shown."
									: CONTROLS[name].note}
							</p>
							{control && inForce ? (
								<p className="mt-1 text-[13px] text-ink-muted">
									Set {minuteOf(control.set_at)} UTC by {control.set_by ?? "—"}
									{control.reason ? ` — ${control.reason}` : ""}
								</p>
							) : null}
						</div>
						<Chip tone={inForce ? (limit ? "quiet" : "owed") : "good"}>
							{controlState(name, control)}
						</Chip>
						<Link {...reviewOf("control.set", row)} className={buttonClass("secondary")}>
							{inForce
								? "Change"
								: limit
									? "Set a limit"
									: name === "signups"
										? "Slow or pause"
										: "Pause"}
						</Link>
						{control ? (
							<Link {...reviewOf("control.clear", row)} className={buttonClass("secondary")}>
								Clear
							</Link>
						) : null}
					</li>
				);
			})}
		</ul>
	);
}

/** Two panels, which fail on their own. */
export function Switches() {
	const controls = useQuery({
		queryKey: ["controls"],
		queryFn: () => get<ControlState[]>("/api/operator/controls"),
	});
	return (
		<>
			<Panel
				title="Switches that affect everyone"
				note="Each lands on every instance within 30 seconds and is recorded in the audit. A pause ends by itself, within 7 days at most. Use them when something is on fire."
			>
				{controls.error ? (
					<Failed bare error={controls.error} onRetry={() => controls.refetch()} />
				) : controls.data ? (
					<ControlRows names={PAUSES} controls={controls.data} />
				) : (
					<Loading />
				)}
			</Panel>
			<Panel
				title="Limits, for everyone"
				note="A write limit is per account, beneath its own override and above the deployment's setting; the coach's is one sum for all of them. These stay until cleared. Check the request log before setting one: the app retries a refusal, and a limit a real client reaches is a storm."
			>
				{controls.data ? <ControlRows names={LIMITS} controls={controls.data} /> : null}
			</Panel>
		</>
	);
}
