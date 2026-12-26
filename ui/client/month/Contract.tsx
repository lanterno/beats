import { useState } from "react";
import { TimesFields } from "./fields";
import { addMonths, COUNTRIES, inGermany, type Settings } from "./model";
import { type Language, regionName, wordsFor } from "./words";

const FULL_WEEKS = [
	35, 36, 37, 37.5, 38, 38.5, 39, 40, 40.5, 41, 41.5, 42, 42.5, 43, 43.5, 44, 45, 46, 48, 50,
];
const PERCENTS = Array.from({ length: 19 }, (_, i) => 100 - i * 5);

interface Props {
	settings: Settings | null;
	thisMonth: string;
	language: Language;
	onSave: (settings: Settings) => void;
	onCancel?: () => void;
}

/** What the page asks first. All of it is chosen, and nothing typed. */
export function Contract({ settings, thisMonth, language, onSave, onCancel }: Props) {
	const [picked, setDraft] = useState<Settings>(
		settings ?? {
			fullWeek: 0,
			percent: 100,
			canton: "",
			weekdays: [0, 1, 2, 3, 4],
			usual: { start: 480, end: 1020, breaks: [[720, 756]] },
			opening: 0,
			from: thisMonth,
		},
	);
	// Until somebody picks the hours, what is usual where they work.
	const usualWeek = inGermany(picked.canton) ? 40 : 42;
	const draft = { ...picked, fullWeek: picked.fullWeek || usualWeek };
	const words = wordsFor(language, draft.canton);
	const set = (change: Partial<Settings>) => setDraft((d) => ({ ...d, ...change }));
	const number = new Intl.NumberFormat(words.locale);
	const opening = Math.abs(draft.opening);
	const behind = draft.opening < 0;
	// The sign has to outlive a balance of nothing, which has none.
	const [minus, setMinus] = useState(behind);
	const setOpening = (minutes: number, less = minus) => set({ opening: less ? -minutes : minutes });

	const months = Array.from({ length: 25 }, (_, i) => addMonths(thisMonth, 1 - i));
	if (!months.includes(draft.from)) months.push(draft.from);

	return (
		<form
			className="panel contract"
			onSubmit={(e) => {
				e.preventDefault();
				onSave(draft);
			}}
		>
			<h2>{words.about}</h2>
			<label>
				<span>{words.region}</span>
				<select required value={draft.canton} onChange={(e) => set({ canton: e.target.value })}>
					<option value="" disabled>
						{words.choose}
					</option>
					{COUNTRIES.map(({ code: country, regions }) => (
						<optgroup key={country} label={words.countries[country]}>
							{regions.map(({ code }) => (
								<option key={code} value={code}>
									{regionName(code, language)}
								</option>
							))}
						</optgroup>
					))}
				</select>
			</label>
			<label>
				<span>{words.fullWeek}</span>
				<select value={draft.fullWeek} onChange={(e) => set({ fullWeek: Number(e.target.value) })}>
					{FULL_WEEKS.map((hours) => (
						<option key={hours} value={hours}>
							{number.format(hours)}
						</option>
					))}
				</select>
			</label>
			<label>
				<span>{words.percent}</span>
				<select value={draft.percent} onChange={(e) => set({ percent: Number(e.target.value) })}>
					{PERCENTS.map((percent) => (
						<option key={percent} value={percent}>
							{percent}%
						</option>
					))}
				</select>
			</label>
			<fieldset>
				<legend>{words.weekdays}</legend>
				<div className="pills">
					{[0, 1, 2, 3, 4].map((day) => {
						// 5 January 2026 was a Monday.
						const date = new Date(Date.UTC(2026, 0, 5 + day));
						const on = draft.weekdays.includes(day);
						const toggled = on ? draft.weekdays.filter((d) => d !== day) : [...draft.weekdays, day];
						return (
							<button
								key={day}
								type="button"
								aria-pressed={on}
								onClick={() => set({ weekdays: toggled.sort() })}
							>
								{date.toLocaleDateString(words.locale, { weekday: "short", timeZone: "UTC" })}
							</button>
						);
					})}
				</div>
			</fieldset>
			<fieldset>
				<legend>{words.usual}</legend>
				<TimesFields times={draft.usual} words={words} onChange={(usual) => set({ usual })} />
			</fieldset>
			<label>
				<span>{words.from}</span>
				<select value={draft.from} onChange={(e) => set({ from: e.target.value })}>
					{months.map((month) => (
						<option key={month} value={month}>
							{new Date(month).toLocaleDateString(words.locale, {
								month: "long",
								year: "numeric",
								timeZone: "UTC",
							})}
						</option>
					))}
				</select>
			</label>
			<fieldset>
				<legend>{words.opening}</legend>
				<select
					aria-label={words.hours}
					value={Math.floor(opening / 60)}
					onChange={(e) => setOpening(Number(e.target.value) * 60 + (opening % 60))}
				>
					{Array.from({ length: Math.max(301, Math.floor(opening / 60) + 1) }, (_, hours) => (
						<option key={hours} value={hours}>
							{hours} h
						</option>
					))}
				</select>{" "}
				<select
					aria-label={words.minutes}
					value={opening % 60}
					onChange={(e) => setOpening(opening - (opening % 60) + Number(e.target.value))}
				>
					{Array.from({ length: 60 }, (_, minutes) => (
						<option key={minutes} value={minutes}>
							{minutes} min
						</option>
					))}
				</select>{" "}
				<select
					aria-label={words.opening}
					value={minus ? "minus" : "plus"}
					onChange={(e) => {
						const less = e.target.value === "minus";
						setMinus(less);
						setOpening(opening, less);
					}}
				>
					<option value="plus">{words.ahead}</option>
					<option value="minus">{words.behind}</option>
				</select>
			</fieldset>
			{settings && <p className="soft">{words.aboutNote}</p>}
			<div className="buttons">
				<button type="submit" className="primary">
					{settings ? words.save : words.begin}
				</button>
				{onCancel && (
					<button type="button" onClick={onCancel}>
						{words.cancel}
					</button>
				)}
			</div>
		</form>
	);
}
