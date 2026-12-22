/**
 * Live health (docs/backoffice.md § The pages, Today): a host that is down,
 * availability against the target, the share of 5xx, p95 latency, mail that
 * did not go out, and active instances against their ceiling. Fails on its
 * own: a Google failure never takes the rest of a page with it.
 */

import type { HealthReport } from "@/shared/api/schema";
import { useConsole } from "@/shared/lib/console";
import { whole } from "@/shared/lib/format";
import { freshness, healthHeadline, instancesOf, percent, useHealth } from "@/shared/lib/health";
import { Facts, Panel, Prose } from "@/shared/ui";
import { Answer } from "./Answer";

/** The figures, under what is wrong right now where something is. */
function figuresOf(report: HealthReport): Array<[string, string]> {
	const f = report.figures;
	if (!f) return [];
	return [
		...(f.hosts_down ?? []).map(({ host, places }): [string, string] => [
			host,
			`Failing its uptime checks, from ${places} places`,
		]),
		["Up, last day", percent(f.availability)],
		["5xx, last hour", percent(f.error_share)],
		[
			"p95 latency, last hour",
			f.p95_latency_ms === null || f.p95_latency_ms === undefined
				? "no data"
				: `${whole(Math.round(f.p95_latency_ms))} ms`,
		],
		["Mails not sent, last hour", whole(f.mails_failed)],
		["Active instances now", instancesOf(report)],
	];
}

export function HealthPanel() {
	const health = useHealth();
	const links = useConsole();
	const report = health.data;
	return (
		<Panel title="Health" note={report ? (freshness(report) ?? healthHeadline(report)) : undefined}>
			<Answer of={health}>
				{(answered) =>
					answered.state === "unavailable" || !answered.figures ? (
						<Prose>
							Monitoring answers only on Google Cloud, with the operator allowed to read it.
							{links ? (
								<>
									{" "}
									<a href={links.monitoring} className="link">
										Open the Monitoring console
									</a>
									.
								</>
							) : null}
						</Prose>
					) : (
						<>
							<Facts items={figuresOf(answered)} />
							{links ? (
								<Prose>
									<a href={links.monitoring} className="link">
										The full dashboard
									</a>
								</Prose>
							) : null}
						</>
					)
				}
			</Answer>
		</Panel>
	);
}
