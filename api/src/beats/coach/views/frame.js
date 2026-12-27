// What every view shares: the few messages a host and a view exchange (MCP Apps, 2026-01-26),
// and drawing. Everything written by a person goes in as text, never as markup.
const view = document.getElementById("view");
const SVG = "http://www.w3.org/2000/svg";
let lang;
let last;

function el(tag, props, ...inside) {
	const node = document.createElement(tag);
	return fill(node, props, inside);
}
function svg(tag, props, ...inside) {
	return fill(document.createElementNS(SVG, tag), props, inside);
}
function fill(node, props, inside) {
	for (const [name, value] of Object.entries(props ?? {}))
		if (value != null && value !== false) node.setAttribute(name, value);
	node.append(...inside.flat().filter((one) => one != null && one !== false && one !== ""));
	return node;
}

/** "7h 30m", as the app writes a length. */
function length(minutes) {
	const all = Math.round(Math.abs(minutes));
	const h = Math.floor(all / 60);
	const m = all % 60;
	return h && m ? `${h}h ${m}m` : h ? `${h}h` : `${m}m`;
}
const hours = (h) => length(h * 60);
const tenth = (h) => `${Number(Math.abs(h).toFixed(1))} h`;
const signed = (h) => {
	const text = tenth(h);
	return text === "0 h" ? text : `${h > 0 ? "+" : "−"}${text}`;
};
/** A day, or the days a week has, from YYYY-MM-DD. */
function day(iso, options = { day: "numeric", month: "short" }, plus = 0) {
	const [y, m, d] = iso.split("-").map(Number);
	const at = new Date(Date.UTC(y, m - 1, d + plus));
	return at.toLocaleDateString(lang, { ...options, timeZone: "UTC" });
}
/** The person's own clock, which each time is written on already. */
const clock = (iso) => iso.slice(11, 16);
const minuteOfDay = (iso) => Number(iso.slice(11, 13)) * 60 + Number(iso.slice(14, 16));

function balance(of) {
	const word = { over: "over", owed: "owed", even: "" }[of.direction];
	return el("span", { class: `num ${of.direction}` }, signed(of.hours), word && ` ${word}`);
}
function heading(title, beside) {
	return el("header", null, el("h1", null, title), beside && el("p", { class: "num" }, beside));
}
function limited(data) {
	return (
		data.covers !== "every project" &&
		el("p", { class: "quiet" }, "Only the projects this assistant was given.")
	);
}

/** The hours on the organisation's other projects that the row's contract counts too. */
const others = (row) => row.counted_from_other_projects_hours ?? 0;
const COUNTS_MORE =
	"This contract counts hours on more projects than this assistant was given, so what is left of its week and its balance are not told.";

function show(result) {
	last = result;
	const data = result?.structuredContent;
	view.replaceChildren();
	if (!data || result.isError) return;
	view.append(...draw(data).flat().filter(Boolean));
	view.removeAttribute("aria-busy");
}

function send(message) {
	window.parent.postMessage({ jsonrpc: "2.0", ...message }, "*");
}
function dress(context) {
	if (context?.locale) {
		try {
			lang = Intl.getCanonicalLocales(context.locale)[0];
		} catch {}
	}
	if (context?.theme) document.documentElement.dataset.theme = context.theme;
	const font = context?.styles?.variables?.["--font-sans"];
	if (font) document.documentElement.style.setProperty("--font-sans", font);
}

if (matchMedia("(prefers-color-scheme: dark)").matches)
	document.documentElement.dataset.theme = "dark";
window.addEventListener("message", ({ source, data }) => {
	if (source !== window.parent || data?.jsonrpc !== "2.0") return;
	if (data.id === 1 && data.result) {
		dress(data.result.hostContext);
		send({ method: "ui/notifications/initialized" });
	} else if (data.method === "ui/notifications/host-context-changed") {
		const before = lang;
		dress(data.params);
		if (lang !== before) show(last);
	} else if (data.method === "ui/notifications/tool-result") show(data.params);
	else if (data.method === "ping" || data.method === "ui/resource-teardown")
		send({ id: data.id, result: {} });
	else if (data.method && data.id !== undefined)
		send({ id: data.id, error: { code: -32601, message: "Method not found" } });
});
new ResizeObserver(() => {
	const { height } = document.documentElement.getBoundingClientRect();
	send({
		method: "ui/notifications/size-changed",
		// As wide as it was given: without a scrollbar's part, a host that obeys would make it
		// narrower each time one shows.
		params: { width: window.innerWidth, height: Math.ceil(height) },
	});
}).observe(document.documentElement);
send({
	id: 1,
	method: "ui/initialize",
	params: {
		appInfo: { name: document.title, version: "1" },
		appCapabilities: { availableDisplayModes: ["inline"] },
		protocolVersion: "2026-01-26",
	},
});
