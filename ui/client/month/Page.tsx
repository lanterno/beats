import { type ReactNode, useRef, useState } from "react";
import { APP_NAME } from "../shared/config/brand";
import { Contract } from "./Contract";
import { length } from "./fields";
import { download, pressed, useSheet } from "./keep";
import { Month } from "./Month";
import {
	addMonths,
	closes,
	daysOf,
	holidaysKnown,
	owed,
	owesOn,
	readSheet,
	type Sheet,
	worked,
} from "./model";
import { type Language, regionName, wordsFor } from "./words";

/** Today on the visitor's own calendar. */
function localToday(): string {
	const now = new Date();
	const midnight = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
	return new Date(midnight).toISOString().slice(0, 10);
}

export function Page({ language }: { language: Language }) {
	const { sheet, keep, refused } = useSheet();
	const { settings } = sheet;
	const words = wordsFor(language, settings?.canton);
	const today = localToday();
	const thisMonth = today.slice(0, 7);
	const [month, setMonth] = useState(thisMonth);
	const [editing, setEditing] = useState(false);

	// Months are text here, which Math.max does not order.
	const shown = [month, settings?.from ?? month].sort()[1]!;

	return (
		<Frame language={language}>
			{refused && (
				<p role="alert" className="panel screen">
					{words.notSaved}
				</p>
			)}
			{settings && !editing ? (
				<Filled
					key={settings.from}
					sheet={sheet}
					month={shown}
					today={today}
					language={language}
					onMonth={setMonth}
					onChange={keep}
					onEdit={() => setEditing(true)}
				/>
			) : (
				<Contract
					settings={settings}
					thisMonth={thisMonth}
					language={language}
					onCancel={settings ? () => setEditing(false) : undefined}
					onSave={(next) => {
						keep({ ...sheet, settings: next });
						setEditing(false);
					}}
				/>
			)}
			<Backup sheet={sheet} today={today} language={language} onRead={keep} />
		</Frame>
	);
}

/**
 * The page around the sheet, the same for everybody. Alone it is what the HTML holds before
 * the script has run (unscripted.tsx), so nothing in it may read the clock, the storage or
 * the browser, and a word added here is in the HTML too.
 */
export function Frame({ language, children }: { language: Language; children?: ReactNode }) {
	const words = wordsFor(language);
	return (
		<main className={children === undefined ? "unscripted" : undefined}>
			<nav className="screen">
				<a href="/">{APP_NAME}</a>
				<a
					href={language === "de" ? "/month.html" : "/monat.html"}
					hrefLang={language === "de" ? "en" : "de"}
				>
					{words.other}
				</a>
			</nav>
			<header className="screen">
				<h1>{words.title}</h1>
				<p>{words.lead}</p>
				<p className="soft">{words.kept}</p>
			</header>
			{children}
			<Links language={language} />
			<footer className="screen soft">
				<a href="/overtime-balance.html">{words.how}</a>
				<a href="/privacy.html#the-month-sheet">{words.privacy}</a>
				<a href="/imprint.html">{language === "de" ? "Impressum" : "Imprint"}</a>
			</footer>
		</main>
	);
}

interface FilledProps {
	sheet: Sheet;
	month: string;
	today: string;
	language: Language;
	onMonth: (month: string) => void;
	onChange: (sheet: Sheet) => void;
	onEdit: () => void;
}

function Filled({ sheet, month, today, language, onMonth, onChange, onEdit }: FilledProps) {
	const settings = sheet.settings!;
	const words = wordsFor(language, settings.canton);
	const dates = daysOf(month);
	const said = dates.filter((date) => sheet.days[date]);
	const done = said.reduce((sum, date) => sum + worked(sheet.days[date]!), 0);
	const due = said.reduce((sum, date) => sum + owed(settings, date, sheet.days[date]), 0);
	const open = dates.filter((date) => owesOn(settings, date) && !sheet.days[date]).length;
	const balance = closes(sheet, month)[dates[dates.length - 1]!] ?? 0;
	const name = new Date(month).toLocaleDateString(words.locale, {
		month: "long",
		year: "numeric",
		timeZone: "UTC",
	});
	const region = regionName(settings.canton, language);
	const hours = new Intl.NumberFormat(words.locale).format(settings.fullWeek);
	return (
		<section className="panel sheet">
			<div className="head">
				<button
					type="button"
					className="screen"
					aria-label={words.previous}
					disabled={month <= settings.from}
					onClick={() => onMonth(addMonths(month, -1))}
				>
					‹
				</button>
				<h2>{name}</h2>
				<button
					type="button"
					className="screen"
					aria-label={words.next}
					onClick={() => onMonth(addMonths(month, 1))}
				>
					›
				</button>
			</div>
			<p className="paper sign">
				<span>{words.name}:</span>
				<span>{words.signature}:</span>
			</p>
			<p className="soft terms">
				{words.contract(hours, settings.percent, region)}{" "}
				<button type="button" className="quiet screen" onClick={onEdit}>
					{words.change}
				</button>
			</p>
			{!holidaysKnown(month) && <p role="alert">{words.noHolidays(month.slice(0, 4))}</p>}
			<dl>
				<div>
					<dt>{words.worked}</dt>
					<dd>{length(done)}</dd>
				</div>
				<div>
					<dt>{words.owed}</dt>
					<dd>{length(due)}</dd>
				</div>
				<div>
					<dt>{words.month}</dt>
					<dd>{length(done - due, true)}</dd>
				</div>
				<div className="total">
					<dt>{words.balance}</dt>
					<dd>{length(balance, true)}</dd>
				</div>
			</dl>
			{open > 0 && <p className="soft">{words.plannedDays(open)}</p>}
			<Month
				key={month}
				sheet={sheet}
				settings={settings}
				month={month}
				today={today}
				language={language}
				words={words}
				onChange={onChange}
			/>
			<div className="buttons screen">
				<button type="button" className="primary" onClick={() => window.print()}>
					{words.print}
				</button>
			</div>
		</section>
	);
}

interface BackupProps {
	sheet: Sheet;
	today: string;
	language: Language;
	onRead: (sheet: Sheet) => void;
}

function Backup({ sheet, today, language, onRead }: BackupProps) {
	const words = wordsFor(language);
	const file = useRef<HTMLInputElement>(null);
	const [read, setRead] = useState<Sheet | null>(null);
	const [said, setSaid] = useState("");
	const take = (backup: Sheet) => {
		onRead(backup);
		setRead(null);
		setSaid(words.restored);
	};
	return (
		<section className="screen backup">
			<div className="buttons">
				{sheet.settings && (
					<button
						type="button"
						onClick={() =>
							download(sheet, `${words.title.toLowerCase().replace(" ", "-")}-${today}.json`)
						}
					>
						{words.backup}
					</button>
				)}
				<button type="button" onClick={() => file.current?.click()}>
					{words.restore}
				</button>
			</div>
			<input
				ref={file}
				type="file"
				accept="application/json,.json"
				aria-label={words.restore}
				hidden
				onChange={async (e) => {
					const input = e.currentTarget;
					const text = (await input.files?.[0]?.text()) ?? "";
					input.value = "";
					const backup = readSheet(text);
					if (!backup) return setSaid(words.notASheet);
					setSaid("");
					// Nothing here yet is nothing to lose.
					if (Object.keys(sheet.days).length === 0) take(backup);
					else setRead(backup);
				}}
			/>
			{read && (
				<div className="panel">
					<p>{words.restoreAsk}</p>
					<div className="buttons">
						<button type="button" className="primary" onClick={() => take(read)}>
							{words.replace}
						</button>
						<button type="button" onClick={() => setRead(null)}>
							{words.cancel}
						</button>
					</div>
				</div>
			)}
			<p role="status">{said}</p>
			{/* Once there is something to lose. */}
			{Object.keys(sheet.days).length >= 10 && <p>{words.offer}</p>}
		</section>
	);
}

function Links({ language }: { language: Language }) {
	const words = wordsFor(language);
	const [wanted, setWanted] = useState<string[]>([]);
	const want = (link: "german" | "phone") => (
		<li key={link}>
			{wanted.includes(link) ? (
				<span role="status">{words.thanks}</span>
			) : (
				<button
					type="button"
					className="quiet"
					onClick={() => {
						pressed(link, language);
						setWanted([...wanted, link]);
					}}
				>
					{words[link]}
				</button>
			)}
		</li>
	);
	return (
		<section className="screen more">
			<h2>{words.more}</h2>
			<ul>
				<li>
					<a href="/sign-in" onClick={() => pressed("account", language)}>
						{words.account}
					</a>
				</li>
				{want("german")}
				{want("phone")}
			</ul>
			<p className="soft">{words.counted}</p>
		</section>
	);
}
