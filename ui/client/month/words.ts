/** Everything the month sheet says, in the languages it speaks. */
import { APP_NAME } from "../shared/config/brand";
import { inGermany, type Off, regionOf } from "./model";

export type Language = "en" | "de";

const EN = {
	locale: "en-GB",
	title: "Month sheet",
	lead: "Start, end and breaks of every day, the public holidays of your canton or German state and a balance that carries on from month to month. No account, and nothing to type.",
	kept: "This sheet is kept in this browser and nowhere else. Clearing the site's data deletes it, and Safari does so by itself after seven days of use without a click here. Save a backup now and then.",
	other: "Auf Deutsch",
	about: "Your contract",
	aboutNote:
		"It holds for the whole sheet. If your hours change, save a backup, start again from that month and take the balance with you.",
	fullWeek: "Hours in a full week",
	percent: "You work",
	region: "Canton or state",
	countries: { CH: "Switzerland", DE: "Germany" },
	withHoliday: (region: string, holiday: string) => `${region}, towns with ${holiday}`,
	choose: "Choose",
	weekdays: "On these days",
	usual: "Usually",
	from: "Start the sheet in",
	opening: "Balance before that",
	ahead: "ahead",
	behind: "behind",
	hours: "hours",
	minutes: "minutes",
	begin: "Show my month",
	save: "Save",
	change: "Change",
	previous: "Previous month",
	next: "Next month",
	start: "Start",
	end: "End",
	breaks: "Breaks",
	breakFrom: "Break from",
	breakTo: "Break to",
	addBreak: "Add a break",
	removeBreak: "Remove the break",
	noBreak: "None",
	day: "Day",
	worked: "Worked",
	owed: "Owed",
	difference: "+/−",
	balance: "Balance",
	month: "This month",
	plannedNote: "planned",
	plannedDays: (n: number) =>
		`${n} ${n === 1 ? "day is" : "days are"} only planned, and in no figure here.`,
	week: (n: number) => `Week ${n}`,
	confirmWeek: "Confirm the week",
	edit: (day: string) => `Change ${day}`,
	kinds: {
		worked: "Worked",
		none: "Didn't work",
		vacation: "Vacation",
		sick: "Sick",
		other: "Off, other",
	},
	off: { vacation: "Vacation", sick: "Sick", other: "Off" } satisfies Record<Off, string>,
	half: "Half the day",
	halfOff: (off: string) => `${off}, half the day`,
	asPlanned: "As planned",
	unconfirm: "Take it back",
	done: "Done",
	noHolidays: (year: string) => `This page does not know the holidays of ${year} yet.`,
	print: "Print",
	backup: "Save a backup",
	restore: "Read a backup",
	restoreAsk: "The backup takes the place of the sheet in this browser.",
	replace: "Replace it",
	cancel: "Cancel",
	restored: "The backup is back.",
	notASheet: "That file is no backup of a month sheet.",
	notSaved: "This browser refuses to keep the sheet. Save a backup before you close the page.",
	name: "Name",
	signature: "Date, signature",
	contract: (hours: string, percent: number, region: string) =>
		`${percent}% of ${hours} hours a week, holidays of ${region}`,
	offer:
		"An account keeps days like these safe, on every device. It starts empty: this sheet cannot be taken along yet.",
	more: "Want more than a sheet?",
	account: `${APP_NAME} with a timer and an account, free for one person`,
	german: "I want all of it in German",
	phone: "I want it on my phone",
	thanks: "Thank you. It counts as one.",
	counted: "A press on one of these three adds one to a count. Nothing about you is kept.",
	how: "How the balance is counted",
	privacy: "Privacy",
};

export type Words = typeof EN;

const DE: Words = {
	locale: "de-CH",
	title: "Monatsblatt",
	lead: "Beginn, Ende und Pausen jedes Tages, die Feiertage deines Kantons oder Bundeslands und ein Saldo, der von Monat zu Monat weitergeht. Ohne Konto, und zu tippen gibt es nichts.",
	kept: "Dieses Blatt liegt nur in diesem Browser. Wer die Daten der Website löscht, löscht es mit, und Safari tut das von selbst, wenn du den Browser sieben Tage lang benutzt und hier nichts anklickst. Speichere ab und zu eine Sicherung.",
	other: "In English",
	about: "Dein Vertrag",
	aboutNote:
		"Er gilt für das ganze Blatt. Ändern sich deine Stunden, speichere eine Sicherung, beginne in jenem Monat neu und nimm den Saldo mit.",
	fullWeek: "Stunden in einer vollen Woche",
	percent: "Du arbeitest",
	region: "Kanton oder Bundesland",
	countries: { CH: "Schweiz", DE: "Deutschland" },
	withHoliday: (region, holiday) => `${region}, Orte mit ${holiday}`,
	choose: "Auswählen",
	weekdays: "An diesen Tagen",
	usual: "Normalerweise",
	from: "Das Blatt beginnt im",
	opening: "Saldo davor",
	ahead: "im Plus",
	behind: "im Minus",
	hours: "Stunden",
	minutes: "Minuten",
	begin: "Meinen Monat zeigen",
	save: "Speichern",
	change: "Ändern",
	previous: "Voriger Monat",
	next: "Nächster Monat",
	start: "Beginn",
	end: "Ende",
	breaks: "Pausen",
	breakFrom: "Pause von",
	breakTo: "Pause bis",
	addBreak: "Pause hinzufügen",
	removeBreak: "Pause entfernen",
	noBreak: "Keine",
	day: "Tag",
	worked: "Gearbeitet",
	owed: "Soll",
	difference: "+/−",
	balance: "Saldo",
	month: "Dieser Monat",
	plannedNote: "geplant",
	plannedDays: (n) =>
		`${n} ${n === 1 ? "Tag ist" : "Tage sind"} erst geplant und hier nicht mitgezählt.`,
	week: (n) => `Woche ${n}`,
	confirmWeek: "Woche bestätigen",
	edit: (day) => `${day} ändern`,
	kinds: {
		worked: "Gearbeitet",
		none: "Nicht gearbeitet",
		vacation: "Ferien",
		sick: "Krank",
		other: "Frei, anderes",
	},
	off: { vacation: "Ferien", sick: "Krank", other: "Frei" },
	half: "Halber Tag",
	halfOff: (off) => `${off}, halber Tag`,
	asPlanned: "Wie geplant",
	unconfirm: "Zurücknehmen",
	done: "Fertig",
	noHolidays: (year) => `Die Feiertage von ${year} kennt diese Seite noch nicht.`,
	print: "Drucken",
	backup: "Sicherung speichern",
	restore: "Sicherung einlesen",
	restoreAsk: "Die Sicherung ersetzt das Blatt in diesem Browser.",
	replace: "Ersetzen",
	cancel: "Abbrechen",
	restored: "Die Sicherung ist wieder da.",
	notASheet: "Diese Datei ist keine Sicherung eines Monatsblatts.",
	notSaved:
		"Dieser Browser will das Blatt nicht behalten. Speichere eine Sicherung, bevor du die Seite verlässt.",
	name: "Name",
	signature: "Datum, Unterschrift",
	contract: (hours, percent, region) =>
		`${percent}% von ${hours} Stunden pro Woche, Feiertage: ${region}`,
	offer:
		"In einem Konto sind solche Tage sicher, auf jedem Gerät. Es beginnt leer: Dieses Blatt lässt sich noch nicht mitnehmen.",
	more: "Mehr als ein Blatt?",
	account: `${APP_NAME} mit Timer und Konto, auf Englisch und gratis für eine Person`,
	german: "Ich will das alles auf Deutsch",
	phone: "Ich will es auf dem Handy",
	thanks: "Danke. Das zählt als eine Stimme.",
	counted: "Ein Klick auf eines der drei zählt eins dazu. Über dich wird nichts gespeichert.",
	how: "So wird der Saldo gezählt (Englisch)",
	privacy: "Datenschutz (Englisch)",
};

/** What Germany calls otherwise than Switzerland. */
const DE_GERMANY: Words = {
	...DE,
	locale: "de-DE",
	kinds: { ...DE.kinds, vacation: "Urlaub" },
	off: { ...DE.off, vacation: "Urlaub" },
};

/** The words for somebody who works in `canton`, or has not said where. */
export function wordsFor(language: Language, canton = ""): Words {
	if (language === "en") return EN;
	return inGermany(canton) ? DE_GERMANY : DE;
}

export function regionName(code: string, language: Language): string {
	const { name, extra } = regionOf(code);
	if (!extra) return name;
	return wordsFor(language).withHoliday(name, extra[language === "de" ? 1 : 0]);
}
