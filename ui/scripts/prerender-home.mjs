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
 *
 * And the pages beside the home page (client/pages/homepage/besidePages.ts), one file each, with
 * the app's stylesheet and none of its scripts.
 */
import { copyFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";
import { withPolicy } from "./content-policy.ts";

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
const { home, pagesBeside } = await import(path("dist/home/prerender.js"));
const content = home();
if (!content.includes("<h1")) throw new Error("the home page came out without its heading");

// Somebody with a session is on the way to their own page, so theirs starts empty, and what
// has arrived of this one until then is not shown. Unless the address names a section, which
// is read signed in too (HomeOrDashboard in App.tsx).
const holds = 'location.hash.length < 2 && localStorage.getItem("beats_session_token")';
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
	withPolicy(
		shell
			.replace(EMPTY, () => `<div id="root">${content}</div>\n    ${empty}`)
			.replace(
				"</head>",
				() =>
					`${hide}\n  <link rel="canonical" href="https://lifepete.com/">\n  <script type="application/ld+json">${JSON.stringify(about)}</script>\n</head>`,
			),
	),
);
copyFileSync(path("dist/spa/app.html"), path("dist/spa/404.html"));
console.log(`wrote the home page (${Math.round(content.length / 1024)} KB), and 404.html`);

const inHtml = (text) =>
	text.replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");

/** `text` with what follows the group of `pattern` replaced, in the one place it is found at. */
function once(text, pattern, by) {
	const found = text.match(new RegExp(pattern, "g"))?.length ?? 0;
	if (found !== 1) throw new Error(`${pattern} is in app.html ${found} times, not once`);
	return text.replace(new RegExp(pattern), (_, before) => `${before}${by}`);
}

for (const page of pagesBeside()) {
	const [title, description] = [inHtml(page.title), inHtml(page.description)];
	const url = `https://lifepete.com${page.address}`;
	let html = once(shell, '()<script type="module"[^>]*></script>', "");
	html = html.replace(/<link rel="modulepreload"[^>]*>/g, "");
	html = once(html, "(<title>)[^<]*", title);
	html = once(html, '(<meta\\s+name="description"\\s+content=")[^"]*', description);
	html = once(html, '(property="og:url" content=")[^"]*', url);
	for (const kind of ['property="og', 'name="twitter']) {
		html = once(html, `(${kind}:title"\\s+content=")[^"]*`, title);
		html = once(html, `(${kind}:description"\\s+content=")[^"]*`, description);
	}
	html = once(html, "()(?=</head>)", `  <link rel="canonical" href="${url}">\n`);
	// Cloudflare hides the addresses it finds and adds a script that shows them again. Between
	// these two comments it does neither, and one pair cannot stand inside another.
	const plain = page.content.replaceAll(/<!--\/?email_off-->/g, "");
	html = html.replace(EMPTY, () => `<!--email_off-->${plain}<!--/email_off-->`);

	const count = (piece) => html.split(piece).length - 1;
	// The one script is the shell's own, which stamps the hour. A button would do nothing.
	if (count("<h1") !== 1 || count("<script") !== 1 || count("<button") !== 0)
		throw new Error(`${page.address} needs one heading, one script and no button`);
	for (const [picture] of html.matchAll(/\/assets\/[\w-]+\.webp/g)) {
		if (!existsSync(path(`dist/spa${picture}`)))
			copyFileSync(path(`dist/home${picture}`), path(`dist/spa${picture}`));
	}
	writeFileSync(path(`dist/spa${page.address}`), html);
	console.log(`wrote ${page.address} (${Math.round(html.length / 1024)} KB)`);
}
process.exit(0);
