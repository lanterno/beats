/**
 * The signed-out home page as HTML, for the deploy to write into `index.html`
 * (scripts/prerender-home.mjs): the whole app, so that the browser goes on from it.
 */
import { renderToString } from "react-dom/server";
import { StaticRouter } from "react-router";
import { App } from "./App";

export function home(): string {
	return renderToString(
		<App router={({ children }) => <StaticRouter location="/">{children}</StaticRouter>} />,
	);
}
