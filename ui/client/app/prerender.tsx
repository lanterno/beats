/**
 * The signed-out home page as HTML, for the deploy to write into `index.html`
 * (scripts/prerender-home.mjs): the whole app, so that the browser goes on from it. And the
 * pages beside it, which the browser only shows.
 */
import { renderToStaticMarkup, renderToString } from "react-dom/server";
import { StaticRouter } from "react-router";
import { BESIDE_PAGES } from "@/pages/homepage/besidePages";
import { App } from "./App";

export function home(): string {
	return renderToString(
		<App router={({ children }) => <StaticRouter location="/">{children}</StaticRouter>} />,
	);
}

export function pagesBeside() {
	return BESIDE_PAGES.map(({ Page, ...said }) => ({
		...said,
		content: renderToStaticMarkup(<Page />),
	}));
}
