// The plug-in as GrandTotal runs it: the file evaluated whole, with GrandTotal's own
// functions beside it, and its last line taken. Nobody here has a Mac with GrandTotal,
// so what is made up is GrandTotal's half, from its documentation.
//
//     node --test integrations/grandtotal/plugin.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const PLUGIN = new URL("./LifePete.grandtotalplugin/", import.meta.url);
const CODE = readFileSync(new URL("index.js", PLUGIN), "utf8");
const strings = (language) =>
	new Map(
		[
			...readFileSync(new URL(`${language}.lproj/Localizable.strings`, PLUGIN), "utf8").matchAll(
				/^"(.*?)" = "(.*)";$/gm,
			),
		].map(([, key, said]) => [key, said]),
	);

function run(answers, settings = {}) {
	const asked = [];
	const slept = [];
	const said = vm.runInNewContext(CODE, {
		token: "lpk_x",
		address: "https://api.lifepete.com",
		loadAll: false,
		defaultRate: 0,
		localize: (text) => text,
		grandtotal: { sleep: (seconds) => slept.push(seconds) },
		loadURL: (_method, url, headers) => {
			asked.push({ url, headers });
			const answer = answers[asked.length - 1];
			return typeof answer === "string" ? answer : JSON.stringify(answer);
		},
		...settings,
	});
	// Out of the sandbox's own Array and Object, which deepEqual tells apart from ours.
	return { said: JSON.parse(JSON.stringify(said)), asked, slept };
}

const session = (more = {}) => ({
	id: "a1",
	project_id: "p1",
	project_name: "Website",
	client_name: "Studio Kite",
	start: "2026-03-02T09:00:00+01:00",
	duration_seconds: 5400,
	note: null,
	billable: true,
	minor_units: 2,
	rate_minor: 8500,
	...more,
});
const page = (sessions, next_cursor = null) => ({ sessions, next_cursor });
const refused = (http_error, detail) => ({
	grandtotal_error: "Error",
	http_error,
	server_error: { detail },
});

test("a session is an entry with its own rate", () => {
	const { said } = run([page([session()])]);
	assert.deepEqual(said, [
		{
			uid: "com.lifepete.a1",
			startDate: "2026-03-02T09:00:00+01:00",
			minutes: 90,
			client: "Studio Kite",
			project: "Website",
			notes: "",
			cost: 127.5,
			url: "https://lifepete.com/project/p1",
		},
	]);
});

test("an hour that isn't billable is never offered", () => {
	const sessions = [session({ billable: false, rate_minor: null }), session({ id: "b2" })];
	assert.deepEqual(
		run([page(sessions)]).said.map((one) => one.uid),
		["com.lifepete.b2"],
	);
});

test("a currency without cents, and a session without a rate", () => {
	const yen = session({ minor_units: 0, rate_minor: 9000 });
	assert.equal(run([page([yen])]).said[0].cost, 13500);
	const unpriced = page([session({ rate_minor: null })]);
	assert.equal(run([unpriced], { defaultRate: 100 }).said[0].cost, 150);
	assert.equal(run([unpriced]).said[0].cost, 0);
});

test("every page is read, and a list that breaks off is no list", () => {
	const first = page([session()], "a+b");
	const { said, asked } = run([first, page([session({ id: "b2" })])]);
	assert.equal(said.length, 2);
	assert.equal(asked[1].url, `${asked[0].url}&cursor=a%2Bb`);
	assert.equal(typeof run([first, ""]).said, "string");
});

test("past a minute's requests it waits and goes on", () => {
	const { said, slept } = run([refused(429, "Slow down"), page([session()])]);
	assert.equal(said.length, 1);
	assert.equal(slept.length, 1);
	assert.match(run(Array(9).fill(refused(429, "Slow down"))).said, /Slow down/);
});

test("what went wrong is said", () => {
	assert.match(run([], { token: "" }).said, /API key in/);
	assert.match(run([refused(401, "Invalid token")]).said, /refused the API key/);
	assert.match(run([refused(403, "This account is suspended.")]).said, /suspended/);
	assert.match(run(["<html>"]).said, /did not answer as LifePete/);
	assert.match(run([page([])]).said, /no billable sessions/);
});

test("a server of one's own is asked and linked to", () => {
	const own = { address: "https://time.example.org/ ", token: " lpk_y\n" };
	const { said, asked } = run([page([session()])], own);
	assert.match(asked[0].url, /^https:\/\/time\.example\.org\/api\/v1\/billing\/sessions\?/);
	assert.equal(asked[0].headers.Authorization, "Bearer lpk_y");
	assert.equal(said[0].url, "https://time.example.org/project/p1");
});

test("everything said is there in both languages", () => {
	const plist = readFileSync(new URL("Info.plist", PLUGIN), "utf8");
	const shown = [
		...[...CODE.matchAll(/localize\("(.*?)"\)/g)].map(([, text]) => text),
		...[...plist.matchAll(/<key>(?:label|GlobalsInfo)<\/key>\s*<string>(.*?)<\/string>/g)].map(
			([, text]) => text,
		),
	];
	for (const language of ["en", "de"]) {
		assert.deepEqual([...strings(language).keys()].sort(), [...new Set(shown)].sort(), language);
	}
});
