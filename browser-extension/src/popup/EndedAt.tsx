import { type ReactNode, useState } from "react";
import { duration, minutesBetween, timeFrom } from "../lib/time.ts";

interface Props {
	start: number;
	/** The latest it can have ended. */
	end: number;
	busy: boolean;
	onSave: (end: number) => void;
	/** The other ways out, beside Save. */
	children: ReactNode;
}

/** When it really ended, for a timer that was left on: slid to, never typed. */
export function EndedAt({ start, end, busy, onSave, children }: Props) {
	const total = minutesBetween(start, end);
	const step = total > 180 ? 5 : 1;
	const most = Math.ceil(total / step) * step;
	const [minutes, setMinutes] = useState(most);
	const ended = Math.min(start + minutes * 60_000, end);
	const said = `${timeFrom(start, ended)}, ${duration(minutesBetween(start, ended))}`;
	return (
		<div className="ended">
			{most > step && (
				<label>
					<span>
						Ended at <b className="figures">{said}</b>
					</span>
					<input
						type="range"
						min={step}
						max={most}
						step={step}
						value={minutes}
						aria-label="Ended at"
						aria-valuetext={said}
						onChange={(e) => setMinutes(e.target.valueAsNumber)}
					/>
				</label>
			)}
			<div className="choices">
				{most > step && (
					<button
						type="button"
						className="link"
						disabled={busy || ended === end}
						onClick={() => onSave(ended)}
					>
						Save
					</button>
				)}
				{children}
			</div>
		</div>
	);
}
