import { readFileSync } from "node:fs";
import { expect, type Page, test } from "@playwright/test";
import { inaccessible, sticksOut, WORLD, type World } from "./looks";

/**
 * Every page of the app, on a small phone at dusk and at a desk in the afternoon: axe finds
 * nothing, it does not slide sideways, it has one title, and nothing lands in the console.
 * The people whose pages they are come from `pages.setup.ts`.
 */

/** Each of a page's faults is told, not only the first. */
const softly = expect.configure({ soft: true });

type Who = keyof World["tokens"];
/** An address, whose `:job` and the like are the ids of the world, and who opens it. */
type Look = [who: Who, address: string];

/** What the API refuses on a page that is about the refusal: the browser logs each. */
const REFUSED: Record<string, string> = {
	"/r#wrong": "/api/reports",
	"/connect-assistant": "/api/oauth/authorization/check",
};

const month = new Date().toISOString().slice(0, 7);

const STATUS = {
	state: "degraded",
	message: "The timer is slow to start.",
	affected: ["the web app"],
	updated_at: new Date().toISOString(),
	posts: [
		{ at: new Date().toISOString(), state: "degraded", message: "We are looking.", affected: [] },
	],
};

/** What to open for each of the app's routes. */
const PAGES: Record<string, Look[]> = {
	"/": [["nobody", "/"]],
	"/sign-in": [
		["nobody", "/sign-in"],
		["nobody", "/sign-in?new"],
	],
	"/auth/callback/:provider?": [["nobody", "/auth/callback"]],
	"/r/:token?": [
		["nobody", "/r#:report"],
		["nobody", "/r#wrong"],
	],
	"/status": [["nobody", "/status"]],
	"/project/:projectId/month": [["kim", `/project/:job/month?month=${month}`]],
	"/organisations/:id/record/month": [
		["nora", `/organisations/:organisation/record/month?month=${month}`],
	],
	"/organisations/:id/visible/month": [
		["kim", `/organisations/:organisation/visible/month?month=${month}`],
	],
	"/app": [
		["newcomer", "/app"],
		["kim", "/app"],
		["nora", "/app"],
	],
	"/insights": [
		["newcomer", "/insights"],
		["kim", "/insights"],
	],
	"/insights/digests": [["kim", "/insights/digests"]],
	"/insights/month/:yearMonth": [["kim", `/insights/month/${month}`]],
	"/insights/year/:year": [["kim", `/insights/year/${month.slice(0, 4)}`]],
	"/projects": [
		["newcomer", "/projects"],
		["kim", "/projects"],
	],
	"/project/:projectId": [
		["kim", "/project/:job"],
		["kim", "/project/:side"],
		["kim", "/project/:client"],
		["kim", "/project/:managed"],
	],
	"/clients": [
		["newcomer", "/clients"],
		["kim", "/clients"],
	],
	"/organisations": [
		["newcomer", "/organisations"],
		["kim", "/organisations"],
	],
	"/organisations/join/:token?": [["newcomer", "/organisations/join#:invitation"]],
	"/organisations/:id": [
		["kim", "/organisations/:organisation"],
		["nora", "/organisations/:organisation"],
	],
	"/organisations/:id/record": [["nora", "/organisations/:organisation/record"]],
	"/organisations/:id/visible": [["kim", "/organisations/:organisation/visible"]],
	"/organisations/:id/archive": [["kim", "/organisations/:organisation/archive"]],
	"/plan": [
		["newcomer", "/plan"],
		["kim", "/plan"],
	],
	"/coach": [["kim", "/coach"]],
	"/settings": ["appearance", "notifications", "integrations", "daemon", "security", "data"].map(
		(tab) => ["kim", `/settings?tab=${tab}`],
	),
	"/assistant-requests/:id": [["kim", "/assistant-requests/:request"]],
	"/connect-assistant": [["kim", "/connect-assistant"]],
	"/connect-browser": [
		["kim", `/connect-browser?redirect_uri=https://${"a".repeat(32)}.chromiumapp.org/`],
	],
	"*": [["nobody", "/no-such-page"]],
};

// They share the people and change nothing, so they need not wait for one another.
test.describe.configure({ mode: "parallel" });

test("every route of the app is opened here", () => {
	const app = readFileSync("client/app/App.tsx", "utf8");
	const routes = [...app.matchAll(/<Route\s+path="([^"]+)"/g)].map((m) => m[1]);
	expect(routes.sort()).toEqual(Object.keys(PAGES).sort());
});

test.use({
	storageState: { cookies: [], origins: [] },
	reducedMotion: "reduce",
	timezoneId: "UTC",
	locale: "en-GB",
});

/** What is opened on a page, by the names of what is pressed for it, one after another. */
const OPENED: [...look: Look, ...presses: RegExp[]][] = [
	["kim", "/projects", /^New project$/, /^Color/],
	["kim", "/app", /^Quick log/],
	["kim", "/project/:job", /^Project settings$/],
	["kim", "/project/:job", /^Book time off$/],
	["kim", "/project/:job", /^Adjust balance$/],
	["kim", "/project/:job", /^Change contract from/],
	["kim", "/project/:job", /^Holidays/],
	["kim", "/project/:client", /^Change from/],
	["kim", "/project/:client", /^\+ Set a budget$/],
	["kim", "/project/:managed", /^Ask for time off$/],
	["kim", "/clients", /^New client$/],
	["kim", "/clients", /^Share a report/],
	["kim", "/clients", /^Edit Studio Kite's budget$/],
	["newcomer", "/organisations", /^New organisation$/],
	["nora", "/organisations/:organisation?tab=projects", /^Contract/],
	["nora", "/organisations/:organisation?tab=projects", /^Company holidays/],
	["kim", "/insights", /^Filter by project/],
	["kim", "/insights?tab=flow"],
	["kim", "/insights?tab=time"],
	["kim", "/insights?tab=reviews"],
	["nora", "/organisations/:organisation?tab=approvals"],
];

/** Opens an address as somebody, and answers with what lands in the console from then on. */
async function open(page: Page, who: Who, address: string, theme: string): Promise<string[]> {
	const { tokens, ids } = JSON.parse(readFileSync(WORLD, "utf8")) as World;
	const problems: string[] = [];
	page.on("pageerror", (error) => problems.push(String(error)));
	page.on("console", (said) => {
		const { url } = said.location();
		const refused = REFUSED[address] && url.endsWith(REFUSED[address]);
		if (said.type() === "error" && !refused) problems.push(`${said.text()} (${url})`);
	});
	await page.addInitScript(
		([token, theme]) => {
			if (token) localStorage.setItem("beats_session_token", token);
			localStorage.setItem("beats_theme", theme);
		},
		[tokens[who], theme],
	);
	await page.route("**/made-up-status.json", (route) =>
		address === "/status" ? route.fulfill({ json: STATUS }) : route.fallback(),
	);
	await page.goto(address.replace(/:(\w+)/g, (all, id) => ids[id as "job"] ?? all));
	await page.waitForLoadState("networkidle");
	return problems;
}

for (const [width, theme] of [
	[360, "dusk"],
	[1440, "afternoon"],
] as const) {
	test.describe(`${width} px wide`, () => {
		test.use({ viewport: { width, height: 800 } });

		for (const [who, address] of Object.values(PAGES).flat()) {
			test(`${who}: ${address}`, async ({ page }) => {
				const problems = await open(page, who, address, theme);
				await softly(page.locator("h1"), "titles").toHaveCount(1);
				softly(await inaccessible(page), "axe").toEqual([]);
				softly(await sticksOut(page), "sticks out").toEqual([]);
				softly(problems, "console").toEqual([]);
			});
		}

		for (const [who, address, ...presses] of OPENED) {
			test(`${who}: ${address} ${presses.map((p) => p.source).join(" ")}`, async ({ page }) => {
				const problems = await open(page, who, address, theme);
				// The page's or the dialog's, and not the sidebar's.
				for (const name of presses)
					await page.locator("main, [role=dialog]").getByRole("button", { name }).last().click();
				softly(await inaccessible(page), "axe").toEqual([]);
				softly(await sticksOut(page), "sticks out").toEqual([]);
				softly(problems, "console").toEqual([]);
			});
		}
	});
}

test("the menu of a phone", async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 800 });
	await open(page, "kim", "/app", "dusk");
	await page.getByRole("button", { name: "Open menu" }).click();
	await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
	expect(await inaccessible(page)).toEqual([]);
});

test("the commands, by the keyboard alone", async ({ page }) => {
	await page.setViewportSize({ width: 1440, height: 800 });
	await open(page, "kim", "/insights", "afternoon");
	const search = page.getByRole("button", { name: /^Search & commands/ });
	await search.focus();
	await page.keyboard.press("Enter");
	const field = page.getByRole("combobox", { name: "Search projects and actions" });
	await expect(field).toBeFocused();
	expect(await inaccessible(page)).toEqual([]);
	await page.keyboard.press("Tab");
	await expect(field).toBeFocused();
	await page.keyboard.press("Escape");
	await expect(search).toBeFocused();
});
