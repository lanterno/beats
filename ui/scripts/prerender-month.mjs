/**
 * Writes the month sheet's words into its two built pages, so that they can be read without
 * running a script, as many search engines, assistants and link previews do.
 *
 *   pnpm build:month
 *
 * Only what is the same for everybody (`Frame` in client/month/Page.tsx). The script draws
 * the page anew in its place and goes on from nothing here: the sheet is the browser's.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const path = (name) => fileURLToPath(new URL(`../${name}`, import.meta.url));
const EMPTY = '<div id="root"></div>';

process.env.NODE_ENV = "production";
const { unscripted } = await import(path("dist/month/unscripted.js"));

for (const [file, language] of [
	["month.html", "en"],
	["monat.html", "de"],
]) {
	const shell = readFileSync(path(`dist/spa/${file}`), "utf8");
	if (shell.split(EMPTY).length !== 2) throw new Error(`${file} has no ${EMPTY}, or more than one`);
	// main.tsx picks the language by this attribute, so the words must be in the same one.
	if (!shell.includes(`<html lang="${language}">`))
		throw new Error(`${file} is not in ${language}`);
	const content = unscripted(language);
	if (!content.includes("<h1")) throw new Error(`${file} came out without its heading`);
	// By a function: a `$` in the text would mean something to replace() otherwise.
	writeFileSync(
		path(`dist/spa/${file}`),
		shell.replace(EMPTY, () => `<div id="root">${content}</div>`),
	);
}
console.log("wrote the month sheet's words into month.html and monat.html");
