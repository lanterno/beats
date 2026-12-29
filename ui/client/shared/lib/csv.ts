/**
 * Cells of a CSV file the page writes itself (RFC 4180): the ledger copied
 * to the clipboard, and a client's month saved as a file.
 */

/** One cell: a blank for null, and quotes where the text holds a comma, a quote or a line end. */
export function csvCell(value: string | number | null): string {
	if (value === null) return "";
	const text = String(value);
	return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/**
 * A cell of text somebody typed, a client's name or a project's: an
 * apostrophe goes in front of one that starts with `=`, `+`, `-`, `@`, a tab
 * or a carriage return, which a spreadsheet would otherwise run as a
 * formula. A figure of ours never comes through here: an apostrophe would
 * make it text.
 */
export function typedCsvCell(text: string): string {
	return csvCell(/^[=+\-@\t\r]/.test(text) ? `'${text}` : text);
}
