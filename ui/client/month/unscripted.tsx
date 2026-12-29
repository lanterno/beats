/**
 * The month sheet before its script, for scripts/prerender-month.mjs to write into the built
 * pages. The script draws the page anew and goes on from nothing here.
 */
import { renderToStaticMarkup } from "react-dom/server";
import { Frame } from "./Page";
import type { Language } from "./words";

export function unscripted(language: Language): string {
	return renderToStaticMarkup(<Frame language={language} />);
}
