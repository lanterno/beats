import type { Span, Times } from "./model";
import type { Words } from "./words";

const pad = (n: number) => String(n).padStart(2, "0");

/** "08:05" */
export const clock = (at: number) => `${pad(Math.floor(at / 60) % 24)}:${pad(at % 60)}`;

/** "8:24", "−0:30": hours and minutes. With `signed`, a plus too. */
export function length(minutes: number, signed = false): string {
	const total = Math.round(Math.abs(minutes));
	const sign = total === 0 ? "" : minutes < 0 ? "−" : signed ? "+" : "";
	return `${sign}${Math.floor(total / 60)}:${pad(total % 60)}`;
}

const FIVES = Array.from({ length: 288 }, (_, i) => i * 5);

interface TimeProps {
	label: string;
	value: number;
	onChange: (at: number) => void;
}

/** A time picked from a list, in fives. */
export function Time({ label, value, onChange }: TimeProps) {
	return (
		<select aria-label={label} value={value} onChange={(e) => onChange(Number(e.target.value))}>
			{(FIVES.includes(value) ? FIVES : [...FIVES, value].sort((a, b) => a - b)).map((at) => (
				<option key={at} value={at}>
					{clock(at)}
				</option>
			))}
		</select>
	);
}

interface TimesProps {
	times: Times;
	words: Words;
	onChange: (times: Times) => void;
}

/** Start, end and any number of breaks. */
export function TimesFields({ times, words, onChange }: TimesProps) {
	const { start, end, breaks } = times;
	const setBreak = (i: number, span: Span) =>
		onChange({ ...times, breaks: breaks.map((b, at) => (at === i ? span : b)) });
	// Half an hour in the middle, or after the last one.
	const last = breaks[breaks.length - 1];
	const next = last ? Math.min(last[1] + 120, 1380) : 720;
	return (
		<div className="times">
			<span>
				<Time
					label={words.start}
					value={start}
					onChange={(at) => onChange({ ...times, start: at })}
				/>
				{" – "}
				<Time label={words.end} value={end} onChange={(at) => onChange({ ...times, end: at })} />
			</span>
			{breaks.map(([from, to], i) => (
				<span key={i}>
					<small>{words.breakFrom}</small>
					<Time label={words.breakFrom} value={from} onChange={(at) => setBreak(i, [at, to])} />
					{" – "}
					<Time label={words.breakTo} value={to} onChange={(at) => setBreak(i, [from, at])} />
					<button
						type="button"
						className="quiet"
						aria-label={words.removeBreak}
						title={words.removeBreak}
						onClick={() => onChange({ ...times, breaks: breaks.filter((_, at) => at !== i) })}
					>
						×
					</button>
				</span>
			))}
			<button
				type="button"
				className="quiet"
				onClick={() => onChange({ ...times, breaks: [...breaks, [next, next + 30]] })}
			>
				+ {words.addBreak}
			</button>
		</div>
	);
}
