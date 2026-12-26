/** Everything the plugin says, in the languages it speaks. */
import { getLanguage } from "obsidian";
import type { Off } from "./model.ts";

const EN = {
	locale: "en-GB",
	title: "Work hours",
	open: "Open sidebar",
	toggle: "Start or stop the clock",
	start: "Start",
	stop: "Stop",
	runningSince: (at: string) => `Running since ${at}`,
	forgotten: "The clock was left running. Enter when you stopped.",
	balance: "Balance",
	asOf: "at the end of yesterday",
	from: (day: string) => `Counting starts on ${day}.`,
	today: "Today",
	workedToday: "Worked today",
	ofOwed: (worked: string, owed: string) => `${worked} of ${owed}`,
	previousWeek: "Previous week",
	nextWeek: "Next week",
	thisWeek: "This week",
	weekOf: (day: string) => `Week of ${day}`,
	day: "Day",
	hours: "Hours",
	worked: "Worked",
	owed: "Owed",
	difference: "+/−",
	total: "Total",
	untilYesterday: "Until yesterday",
	change: (day: string) => `Change ${day}`,
	emptyDays: (n: number) =>
		n === 1
			? "Nothing is written for one working day:"
			: `Nothing is written for ${n} working days:`,
	unread: "These lines can't be read, so they are in no figure:",
	unreadLine: (month: string, line: number, text: string) => `${month}, line ${line}: ${text}`,
	unreadDay: (line: number) =>
		`Line ${line} of the month's note can't be read. Mend it there first.`,
	failed: "The note couldn't be changed. Nothing was written.",
	nextHoliday: (name: string, day: string) => `Next holiday: ${name}, ${day}`,
	unknownHolidays: (year: string) =>
		`This version doesn't know the holidays of ${year} yet. Update the plugin.`,
	vacation: (year: string, taken: string, all: string) =>
		`Vacation in ${year}: ${taken} of ${all} days`,
	vacationAhead: (days: string) => `${days} still to come`,
	openNote: "Open the month's note",
	bookOff: "Book days off",
	setUpAsk: "Say how many hours you owe to see your balance.",
	setUp: "Set up your hours",
	elsewhere: (path: string) => `Hours are read from ${path}, so this block shows none.`,
	// A day
	kind: "Day off",
	noOff: "No",
	off: { vacation: "Vacation", sick: "Sick", other: "Off, other" } satisfies Record<Off, string>,
	half: "Half the day",
	halfOff: (off: string) => `${off}, half the day`,
	spanFrom: "From",
	spanTo: "To",
	stillRunning: "Leave the end empty while you are still working.",
	addSpan: "Add hours",
	removeSpan: "Remove these hours",
	noStart: "Enter when the hours began.",
	noEnd: "Enter when the hours ended.",
	sameTime: "The hours end when they begin. Enter two different times.",
	changedMeanwhile: "This day was changed elsewhere in the meantime. This is how it stands now.",
	unended: "These hours have no end, so they are in no figure:",
	badRange: "Enter a first and a last day, at most a year apart.",
	nothingToBook:
		"None of these days can be booked: they are weekends or holidays, or already have something on them.",
	badStart: (first: string) => `Choose a day from ${first} on that has no other change.`,
	badNumber: (least: number, most: number) =>
		`Enter a number from ${least} to ${most}. Until then the last one counts.`,
	save: "Save",
	cancel: "Cancel",
	done: "Done",
	first: "First day",
	last: "Last day",
	booked: (n: number) => (n === 1 ? "One day booked." : `${n} days booked.`),
	bookNote: "Weekends, holidays and days that already have something on them are left out.",
	// Settings
	contractFrom: "First day",
	contractFromNote: "Every working day from here on owes its hours.",
	contractChange: "Changed from",
	fullWeek: "Hours in a full week",
	percent: "Percentage you work",
	percentNote: "Your hours are spread evenly over Monday to Friday, whichever days you work.",
	addChange: "My hours changed",
	addChangeNote: "The balance before the change stays as it was.",
	add: "Add",
	remove: "Remove",
	opening: "Balance before the first day",
	openingNote: "What you brought along when counting starts.",
	ahead: "Ahead",
	behind: "Behind",
	openingHours: "Hours",
	openingMinutes: "Minutes",
	country: "Country",
	countryNote: "Its public holidays owe nothing.",
	noCountry: "No public holidays",
	region: "Region",
	wholeCountry: "Only the whole country's",
	weekdays: "Days you usually work",
	weekdaysNote: "You are reminded of an empty day only on these.",
	vacationDays: "Vacation days in a year",
	vacationDaysNote:
		"For a week of five days: a week off costs five, on part-time too. Leave it empty if you don't want them counted.",
	folder: "Folder",
	folderNote: "Holds a note for each month. If you change it, move the notes yourself.",
	about: "Hours on every device, for a team or on an invoice",
	aboutNote:
		"LifePete, whose makers wrote this plugin, does that with an account. This plugin needs none and sends nothing anywhere.",
	aboutOpen: "Website",
};

export type Words = typeof EN;

const DE: Words = {
	locale: "de",
	title: "Arbeitszeit",
	open: "Seitenleiste öffnen",
	toggle: "Uhr starten oder stoppen",
	start: "Starten",
	stop: "Stoppen",
	runningSince: (at) => `Läuft seit ${at}`,
	forgotten: "Die Uhr lief weiter. Gib ein, wann du aufgehört hast.",
	balance: "Saldo",
	asOf: "am Ende von gestern",
	from: (day) => `Gezählt wird ab ${day}.`,
	today: "Heute",
	workedToday: "Heute gearbeitet",
	ofOwed: (worked, owed) => `${worked} von ${owed}`,
	previousWeek: "Vorige Woche",
	nextWeek: "Nächste Woche",
	thisWeek: "Diese Woche",
	weekOf: (day) => `Woche vom ${day}`,
	day: "Tag",
	hours: "Zeiten",
	worked: "Ist",
	owed: "Soll",
	difference: "+/−",
	total: "Total",
	untilYesterday: "Bis gestern",
	change: (day) => `${day} ändern`,
	emptyDays: (n) =>
		n === 1 ? "An einem Arbeitstag steht nichts:" : `An ${n} Arbeitstagen steht nichts:`,
	unread: "Diese Zeilen sind nicht lesbar und deshalb nirgends mitgezählt:",
	unreadLine: (month, line, text) => `${month}, Zeile ${line}: ${text}`,
	unreadDay: (line) =>
		`Zeile ${line} in der Notiz des Monats ist nicht lesbar. Berichtige sie zuerst dort.`,
	failed: "Die Notiz konnte nicht geändert werden. Es steht nichts Neues darin.",
	nextHoliday: (name, day) => `Nächster Feiertag: ${name}, ${day}`,
	unknownHolidays: (year) =>
		`Diese Version kennt die Feiertage von ${year} noch nicht. Aktualisiere das Plugin.`,
	vacation: (year, taken, all) => `Urlaub ${year}: ${taken} von ${all} Tagen`,
	vacationAhead: (days) => `${days} noch vor dir`,
	openNote: "Notiz des Monats öffnen",
	bookOff: "Freie Tage eintragen",
	setUpAsk: "Gib an, wie viele Stunden du arbeiten musst, dann siehst du deinen Saldo.",
	setUp: "Stunden einrichten",
	elsewhere: (path) => `Gelesen werden die Zeiten in ${path}, deshalb zeigt dieser Block keine.`,
	kind: "Frei",
	noOff: "Nein",
	off: { vacation: "Urlaub", sick: "Krank", other: "Frei, anderes" },
	half: "Halber Tag",
	halfOff: (off) => `${off}, halber Tag`,
	spanFrom: "Von",
	spanTo: "Bis",
	stillRunning: "Lass das Ende leer, solange du noch arbeitest.",
	addSpan: "Zeiten hinzufügen",
	removeSpan: "Diese Zeiten entfernen",
	noStart: "Gib ein, wann die Zeit begann.",
	noEnd: "Gib ein, wann die Zeit endete.",
	sameTime: "Beginn und Ende sind gleich. Gib zwei verschiedene Zeiten ein.",
	changedMeanwhile: "Dieser Tag wurde inzwischen anderswo geändert. So steht er jetzt da.",
	unended: "Diese Zeiten haben kein Ende und sind deshalb nirgends mitgezählt:",
	badRange: "Gib einen ersten und einen letzten Tag ein, höchstens ein Jahr auseinander.",
	nothingToBook:
		"Keiner dieser Tage lässt sich eintragen: Es sind Wochenenden oder Feiertage, oder es steht schon etwas da.",
	badStart: (first) => `Wähle einen Tag ab ${first}, an dem keine andere Änderung steht.`,
	badNumber: (least, most) =>
		`Gib eine Zahl von ${least} bis ${most} ein. Bis dahin gilt die letzte.`,
	save: "Speichern",
	cancel: "Abbrechen",
	done: "Fertig",
	first: "Erster Tag",
	last: "Letzter Tag",
	booked: (n) => (n === 1 ? "Ein Tag eingetragen." : `${n} Tage eingetragen.`),
	bookNote: "Wochenenden, Feiertage und Tage, an denen schon etwas steht, bleiben aus.",
	contractFrom: "Erster Tag",
	contractFromNote: "Von da an zählt jeder Arbeitstag mit seinem Soll.",
	contractChange: "Geändert ab",
	fullWeek: "Stunden in einer vollen Woche",
	percent: "Arbeitszeit in Prozent",
	percentNote:
		"Dein Soll verteilt sich zu gleichen Teilen auf Montag bis Freitag, egal an welchen Tagen du arbeitest.",
	addChange: "Meine Stunden haben sich geändert",
	addChangeNote: "Der Saldo vor der Änderung bleibt, wie er war.",
	add: "Hinzufügen",
	remove: "Entfernen",
	opening: "Saldo vor dem ersten Tag",
	openingNote: "Was du mitbringst, wenn das Zählen beginnt.",
	ahead: "Im Plus",
	behind: "Im Minus",
	openingHours: "Stunden",
	openingMinutes: "Minuten",
	country: "Land",
	countryNote: "An seinen Feiertagen ist nichts geschuldet.",
	noCountry: "Keine Feiertage",
	region: "Region",
	wholeCountry: "Nur die des ganzen Landes",
	weekdays: "Tage, an denen du meistens arbeitest",
	weekdaysNote: "Nur an diesen wirst du an einen leeren Tag erinnert.",
	vacationDays: "Urlaubstage im Jahr",
	vacationDaysNote:
		"Für eine Woche mit fünf Tagen: Eine freie Woche kostet fünf, auch in Teilzeit. Lass es leer, wenn sie nicht gezählt werden sollen.",
	folder: "Ordner",
	folderNote:
		"Darin liegt für jeden Monat eine Notiz. Änderst du ihn, verschiebe die Notizen selbst.",
	about: "Stunden auf jedem Gerät, im Team oder auf der Rechnung",
	aboutNote:
		"Das kann LifePete mit einem Konto, von denselben Leuten wie dieses Plugin. Das Plugin braucht keines und schickt nichts irgendwohin.",
	aboutOpen: "Website",
};

export const LANGUAGE: "en" | "de" = getLanguage().startsWith("de") ? "de" : "en";
export const WORDS: Words = LANGUAGE === "de" ? DE : EN;

/** "7:30", and with `signed` "+7:30" or "−7:30". */
export function length(minutes: number, signed = false): string {
	const whole = Math.round(Math.abs(minutes));
	const text = `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
	if (!whole) return text;
	return minutes < 0 ? `−${text}` : signed ? `+${text}` : text;
}

const day = (options: Intl.DateTimeFormatOptions) => {
	const format = new Intl.DateTimeFormat(WORDS.locale, { ...options, timeZone: "UTC" });
	return (date: string) => format.format(new Date(date));
};
export const dayName = day({ weekday: "long", day: "numeric", month: "long" });
export const shortDay = day({ weekday: "short", day: "numeric", month: "short" });
export const fullDate = day({ day: "numeric", month: "long", year: "numeric" });
export const number = (n: number) => new Intl.NumberFormat(WORDS.locale).format(n);
