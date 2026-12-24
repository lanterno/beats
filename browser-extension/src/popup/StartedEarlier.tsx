import { useState } from "react";
import { duration, minutesBetween, timeFrom } from "../lib/time.ts";

interface Props {
	start: number;
	/** The earliest it can have begun. */
	earliest: number;
	busy: boolean;
	onSave: (start: number) => void;
	onClose: () => void;
}

/** When the timer really began, for one started late: slid to, never typed. */
export function StartedEarlier({ start, earliest, busy, onSave, onClose }: Props) {
	const most = Math.floor(minutesBetween(earliest, start));
	const [back, setBack] = useState(Math.min(5, most));
	const began = start - back * 60_000;
	const said = `${timeFrom(start, began)}, ${duration(back)} earlier`;
	return (
		<section className="panel" aria-label="Started earlier?">
			<div className="ended">
				<label>
					<span>
						Started at <b className="figures">{said}</b>
					</span>
					<input
						type="range"
						min={-most}
						max={0}
						value={-back}
						aria-label="Started at"
						aria-valuetext={said}
						onChange={(e) => setBack(-e.target.valueAsNumber)}
					/>
				</label>
				<div className="choices">
					<button
						type="button"
						className="link"
						disabled={busy || back === 0}
						onClick={() => onSave(began)}
					>
						Save
					</button>
					<button type="button" className="link" onClick={onClose}>
						Cancel
					</button>
				</div>
			</div>
		</section>
	);
}
