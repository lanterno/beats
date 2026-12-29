/**
 * Writes the home page into the built site as HTML, so that it can be read without running
 * a script, as many search engines, assistants and link previews do.
 *
 *   pnpm build && pnpm build:home
 *
 * lifepete.com's deploy alone runs it (.github/workflows/ui.yml): a copy somebody runs opens
 * on signing in. `index.html` becomes the home page and nothing else. Every other address is
 * answered with `app.html`, the empty shell the build wrote beside it, by the list in
 * `firebase.json`, and an address nobody knows with the same shell as `404.html`, which
 * Firebase sends with that status.
 */
import { copyFileSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";

const path = (name) => fileURLToPath(new URL(`../${name}`, import.meta.url));
const HOME = path("dist/spa/index.html");
const EMPTY = '<div id="root"></div>';

const shell = readFileSync(path("dist/spa/app.html"), "utf8");
if (shell.split(EMPTY).length !== 2) throw new Error(`app.html has no ${EMPTY}, or more than one`);

process.env.NODE_ENV = "production";
// The modules look at the page as they load, and the page is the home page.
const { window } = new JSDOM("<!doctype html><title></title>", { url: "https://lifepete.com/" });
for (const name of ["window", "document", "localStorage", "sessionStorage"]) {
	Object.defineProperty(globalThis, name, { value: name === "window" ? window : window[name] });
}
const { home } = await import(path("dist/home/prerender.js"));
const content = home();
if (!content.includes("<h1")) throw new Error("the home page came out without its heading");

// Somebody with a session is on the way to their own page, so theirs starts empty, and what
// has arrived of this one until then is not shown.
const holds = 'localStorage.getItem("beats_session_token")';
const hide = `<script>try { if (${holds}) document.documentElement.style.visibility = "hidden"; } catch (e) {}</script>`;
const empty = `<script>
      try {
        if (${holds}) document.getElementById("root").replaceChildren();
      } catch (e) {}
      document.documentElement.style.visibility = "";
    </script>`;

const said = (name) => shell.match(new RegExp(`<meta\\s+name="${name}"\\s+content="([^"]+)"`))[1];
const about = {
	"@context": "https://schema.org",
	"@type": "WebApplication",
	name: shell.match(/property="og:site_name" content="([^"]+)"/)[1],
	url: "https://lifepete.com/",
	description: said("description"),
	applicationCategory: "UtilitiesApplication",
	operatingSystem: "Any, in a browser",
	offers: { "@type": "Offer", price: "0", priceCurrency: "EUR" },
};

// By functions: a `$` in the text would mean something to replace() otherwise.
writeFileSync(
	HOME,
	shell
		.replace(EMPTY, () => `<div id="root">${content}</div>\n    ${empty}`)
		.replace(
			"</head>",
			() =>
				`${hide}\n  <link rel="canonical" href="https://lifepete.com/">\n  <script type="application/ld+json">${JSON.stringify(about)}</script>\n</head>`,
		),
);
copyFileSync(path("dist/spa/app.html"), path("dist/spa/404.html"));
console.log(`wrote the home page (${Math.round(content.length / 1024)} KB), and 404.html`);
process.exit(0);
