/**
 * The last seven nights from Google Health: sleep, HRV and the resting heart
 * rate, each on the day the night ended. Hidden without any, so somebody who
 * never connected it sees no empty card.
 */
import { useBodyDays } from "@/entities/google-health";
import { addIsoDays, formatDuration, parseIsoDate, useToday } from "@/shared/lib";
import { Panel } from "@/shared/ui";
import { LABEL, META } from "./styles";

const NIGHTS = 7;
const CELL = "py-1.5 text-right text-xs font-medium tabular-nums whitespace-nowrap";
const HEAD = "pb-1.5 text-right text-xs font-medium text-muted-foreground";

export function Nights() {
	const today = useToday();
	const { data: days } = useBodyDays(addIsoDays(today, 1 - NIGHTS), today);

	if (!days?.length) return null;

	const longest = Math.max(...days.map((day) => day.sleep_minutes ?? 0), 1);

	return (
		<Panel padding="px-6 py-[22px]" className="space-y-3">
			<div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
				<h2 className={LABEL}>Last seven nights</h2>
				<span className={META}>From Google Health</span>
			</div>
			<table className="w-full">
				<thead>
					<tr>
						<th scope="col" className="sr-only">
							Day
						</th>
						<td className="hidden sm:table-cell" />
						<th scope="col" className={HEAD}>
							Sleep
						</th>
						<th scope="col" className={HEAD}>
							HRV
						</th>
						<th scope="col" className={HEAD}>
							Resting
						</th>
					</tr>
				</thead>
				<tbody>
					{Array.from({ length: NIGHTS }, (_, back) => addIsoDays(today, -back)).map((date) => {
						const day = days.find((d) => d.date === date);
						return (
							<tr key={date}>
								<th scope="row" className="py-1.5 pr-3 w-12 text-left text-xs font-medium">
									{parseIsoDate(date)?.toLocaleDateString(undefined, { weekday: "short" })}
								</th>
								<td className="hidden py-1.5 sm:table-cell" aria-hidden>
									<div className="h-1.5 rounded-full bg-muted overflow-hidden">
										<div
											className="h-full rounded-full bg-tint-vacation-ink"
											style={{ width: `${((day?.sleep_minutes ?? 0) / longest) * 100}%` }}
										/>
									</div>
								</td>
								<td className={`${CELL} pl-3 w-20`}>
									{day?.sleep_minutes ? formatDuration(day.sleep_minutes) : "–"}
								</td>
								<td className={`${CELL} pl-3 w-16`}>
									{day?.hrv_ms ? `${Math.round(day.hrv_ms)} ms` : "–"}
								</td>
								<td className={`${CELL} pl-3 w-16`}>
									{day?.resting_hr_bpm ? `${day.resting_hr_bpm} bpm` : "–"}
								</td>
							</tr>
						);
					})}
				</tbody>
			</table>
		</Panel>
	);
}
