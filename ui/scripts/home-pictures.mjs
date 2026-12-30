/**
 * Takes the pictures of the home page and of the pages beside it, of made-up people in
 * the real app.
 *
 *   node scripts/home-pictures.mjs            # all of them, the app on http://localhost:8080
 *   node scripts/home-pictures.mjs clients    # one run of them, by its name:
 *
 *   alex      start, week
 *   guitar    goal, year, evening
 *   sam       balance, and the README's two: docs/images/web-app.webp and its evening
 *   clients   clients, report
 *   robin     employer
 *   team      approvals, paper: the organisation of made-up-organisation.mjs
 *   preview   the card a shared link shows
 *
 * A picture's alt text on the page says its figures, so a run makes those due again.
 *
 * It needs the web app and an API behind it with an empty database of its own
 * (CLAUDE.md § Testing Strategy has the commands), with no mail set up. Its people
 * sign up with a passkey as anybody would, their history is written through the API's
 * own routes, and the pages are photographed. Nothing here reaches the database, so a
 * picture can only show what the app shows.
 *
 * Run it on a working day from Tuesday on, after lunch: the timer in the picture has run
 * since then, and the guitar's week has begun. `clients`, `report`, `approvals` and `paper`
 * are of last month, and `year` of the year so far. The database has to be empty again for
 * a second go at the same run, whose people have an account by then,
 * and a run started within a minute of another may be refused its sign-ups: five a minute.
 * It writes `client/pages/homepage/pictures/*.webp`, each once wide and once for a phone,
 * and `public/social-preview.jpg` with `docs/images/social-preview.png`, both drawn from
 * `docs/images/social-preview.html`. Never a .png under `public/` or `client/`: the
 * service worker stores each on every installed copy of the app.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { madeUpOrganisation } from "./made-up-organisation.mjs";
import {
	APP,
	addDays,
	browser,
	iso,
	monday,
	now,
	session,
	signUp,
	stranger,
	TIMEZONE,
	today,
	wobble,
	workDay,
	workdays,
} from "./people.mjs";

const OUT = fileURLToPath(new URL("../client/pages/homepage/pictures/", import.meta.url));
const IMAGES = fileURLToPath(new URL("../../docs/images/", import.meta.url));
const PREVIEW = `${IMAGES}social-preview.html`;

/** The widths the app is photographed at: a column of the page, and a phone. */
const SIZES = [
	{ suffix: "", width: 720 },
	{ suffix: "-phone", width: 390 },
];

/**
 * Photographs what `find` answers, with a little of the sky around it, once `prepare` is
 * done: all of it, its first `height` pixels, or down to the end of what `until` answers.
 * One of the sizes may have either for itself.
 */
async function picture(
	page,
	path,
	name,
	find,
	{ height: most, until: last, sizes = SIZES, prepare } = {},
) {
	for (const { suffix, width, height = most, until = last } of sizes) {
		await page.setViewportSize({ width, height: 2400 });
		await page.goto(`${APP}${path}`);
		await prepare?.(page);
		const target = find(page);
		await target.waitFor();
		// The bar at the top of a narrow page floats over what is under it.
		await page.addStyleTag({ content: "header:not(main header) { visibility: hidden }" });
		await page.waitForLoadState("networkidle");
		await page.evaluate(() => document.fonts.ready);
		const box = await target.boundingBox();
		const edge = 12;
		const end = await until?.(page).boundingBox();
		const png = await page.screenshot({
			fullPage: true,
			clip: {
				x: Math.max(0, box.x - edge),
				y: box.y - edge,
				width: Math.min(width, box.width + 2 * edge),
				height: end
					? // A little less, or the line under it is in the picture and nothing below.
						end.y + end.height - box.y + edge - 2
					: Math.min(height ?? Number.POSITIVE_INFINITY, box.height + 2 * edge),
			},
		});
		await write(`${OUT}${name}${suffix}.webp`, png, "image/webp", 0.86);
	}
}

/** The whole window at a desk, in the afternoon and in the evening, for the README. */
async function atBothHours(page, path) {
	await page.setViewportSize({ width: 1366, height: 854 });
	for (const [hour, name] of [
		["dusk", "web-app-dusk"],
		["afternoon", "web-app"],
	]) {
		await page.goto(`${APP}${path}`);
		await page.evaluate((hour) => localStorage.setItem("beats_theme", hour), hour);
		await page.reload();
		await page
			.getByRole("region", { name: "Days" })
			.getByText(/session/)
			.first()
			.waitFor();
		await page.waitForLoadState("networkidle");
		await page.evaluate(() => document.fonts.ready);
		await write(`${IMAGES}${name}.webp`, await page.screenshot(), "image/webp", 0.86, 1640);
	}
}

/** Playwright writes no webp, and a canvas does. `wide` makes it smaller than it was taken. */
async function write(file, png, type, quality, wide) {
	const page = await browser.newPage();
	const [data, width, height] = await page.evaluate(
		async ([source, type, quality, wide]) => {
			const image = new Image();
			image.src = source;
			await image.decode();
			const canvas = document.createElement("canvas");
			canvas.width = wide ?? image.naturalWidth;
			canvas.height = Math.round((image.naturalHeight * canvas.width) / image.naturalWidth);
			const context = canvas.getContext("2d");
			context.imageSmoothingQuality = "high";
			context.drawImage(image, 0, 0, canvas.width, canvas.height);
			return [canvas.toDataURL(type, quality).split(",")[1], canvas.width, canvas.height];
		},
		[`data:image/png;base64,${png.toString("base64")}`, type, quality, wide],
	);
	await page.close();
	const bytes = Buffer.from(data, "base64");
	writeFileSync(file, bytes);
	console.log(
		`${file.split("/").pop()}  ${width}×${height}  ${Math.round(bytes.length / 1024)} KB`,
	);
}

// ───────────────── Alex: a job, a course, a guitar and a podcast ─────────────────

/** The guitar's last week: the day of the week, the hour it began and its minutes. */
const GUITAR_WEEK = [
	[0, 19, 40],
	[2, 20, 35],
	[4, 19, 70],
	[5, 17, 50],
];

/** The week of the first screen: last week, which has no day still to come. */
async function alex() {
	const { page, ask } = await signUp("alex");
	await picture(
		page,
		"/",
		"start",
		(p) => p.locator(".panel", { has: p.getByRole("button", { name: "Start the clock" }) }),
		{
			prepare: async (p) => {
				await p.getByLabel("What are you working on?").fill("Guitar");
				await p.evaluate(() => document.activeElement?.blur());
			},
		},
	);

	const week = addDays(monday, -7);
	const make = (name, color, more = {}) => ask("POST", "/projects/", { name, color, ...more });
	const office = await make("Office", "#5b8bd8", {
		kind: "day_job",
		contract: {
			terms: [{ effective_from: iso(week), schedule_type: "full_time", full_time_hours: 40 }],
			holiday_country: "CH",
			holiday_subdivision: "ZH",
		},
	});
	const years = [...new Set([week, addDays(week, 6)].map((day) => day.getFullYear()))];
	const holidays = await Promise.all(
		years.map((year) => ask("GET", `/meta/holidays?country=CH&subdivision=ZH&year=${year}`)),
	);
	const off = new Set(holidays.flat().map((holiday) => holiday.date));
	for (const [n, day] of workdays(week, addDays(week, 7)).entries()) {
		if (!off.has(iso(day))) await workDay(ask, office.id, day, n, 480 + wobble(n, 18));
	}

	const spanish = await make("Spanish course", "#e08a6d");
	const guitar = await make("Guitar", "#a78bca");
	const podcast = await make("Podcast", "#4f9d8a");
	for (const [project, day, hour, minutes] of [
		...GUITAR_WEEK.map((played) => [guitar, ...played]),
		[spanish, 1, 19, 90],
		[spanish, 3, 19, 45],
		[podcast, 5, 10, 200],
		[podcast, 6, 14, 110],
		[spanish, 6, 18, 60],
	]) {
		await session(ask, project.id, addDays(week, day), hour * 60, minutes);
	}
	await picture(page, "/", "week", (p) => p.getByRole("region", { name: "Week", exact: true }), {
		// Narrower than 640 px the week is a row a day, where a project's name has room.
		sizes: [
			{ suffix: "", width: 560 },
			{ suffix: "-phone", width: 390 },
		],
		prepare: (p) => p.getByRole("button", { name: "Previous week" }).click(),
	});
}

// ───────────────── The same guitar: its goal, and its year ─────────────────

/**
 * An account of its own, so that the week above need not be taken again for these. The
 * goal of three hours was met in three of the last four weeks.
 */
async function guitar() {
	const { page, ask } = await signUp("alex", "guitar.example.com");
	const { id } = await ask("POST", "/projects/", {
		name: "Guitar",
		color: "#a78bca",
		weekly_goal: 3,
		goal_type: "target",
	});
	const play = async (week, sessions) => {
		for (const [day, hour, minutes] of sessions) {
			const date = addDays(week, day);
			if (new Date(date).setHours(hour, minutes) > now) continue;
			await session(ask, id, date, hour * 60, minutes);
		}
	};
	await play(monday, [
		[0, 19, 70],
		[1, 12, 45],
	]);
	await play(addDays(monday, -7), GUITAR_WEEK);
	await play(addDays(monday, -14), [
		[1, 19, 45],
		[3, 20, 60],
		[5, 16, 80],
	]);
	await play(addDays(monday, -21), [
		[0, 19, 40],
		[2, 20, 45],
		[6, 17, 70],
	]);
	await play(addDays(monday, -28), [
		[1, 19, 50],
		[4, 19, 60],
		[5, 15, 100],
	]);

	// The weeks before those: a little on some evenings, more at the weekend, and three
	// weeks without.
	const evenings = [[0, 3], [2], [1, 4], [0, 2, 4], [3], [1, 2]];
	const january = new Date(today.getFullYear(), 0, 1);
	for (let n = 5; addDays(monday, -7 * n) >= january; n++) {
		if ([22, 23, 37].includes(n)) continue;
		const played = evenings[(n * n) % evenings.length].map((day) => [
			day,
			19,
			45 + wobble(n * 5 + day, 25),
		]);
		played.push([5, 15, 125 + wobble(n * 3, 85)]);
		if (n % 3 === 0) played.push([6, 17, 60 + wobble(n, 30)]);
		await play(addDays(monday, -7 * n), played);
	}

	await picture(page, `/project/${id}`, "goal", (p) =>
		p.getByRole("region", { name: "Where you stand" }),
	);
	const grid = (p) => p.locator(".overflow-x-auto", { hasText: "Less" });
	await picture(
		page,
		`/insights#project=${id}`,
		"year",
		(p) => p.locator(".panel", { has: p.getByRole("button", { name: "Previous year" }) }),
		{
			// The year's grid is some 770 px wide. A phone shows the end of it, in whole weeks at
			// this width, and not the legend under its beginning.
			sizes: [
				{ suffix: "", width: 860 },
				{ suffix: "-phone", width: 393, height: 216 },
			],
			prepare: async (p) => {
				await p.getByText(/\d+ active days/).waitFor();
				await grid(p).evaluate((box) => {
					box.scrollLeft = box.scrollWidth;
				});
			},
		},
	);

	// The whole page at dusk, with the guitar in hand.
	await ask("POST", `/projects/${id}/start`, {
		time: new Date(now.getTime() - 25 * 60_000).toISOString(),
	});
	await page.evaluate(() => localStorage.setItem("beats_theme", "dusk"));
	for (const [suffix, width, height] of [
		["", 1366, 800],
		["-phone", 390, 700],
	]) {
		await page.setViewportSize({ width, height });
		await page.goto(`${APP}/project/${id}`);
		await page
			.getByRole("region", { name: "Days" })
			.getByText(/session/)
			.first()
			.waitFor();
		await page.waitForLoadState("networkidle");
		await page.evaluate(() => document.fonts.ready);
		const wide = suffix ? undefined : 2000;
		await write(`${OUT}evening${suffix}.webp`, await page.screenshot(), "image/webp", 0.86, wide);
	}
}

// ───────────────── Sam: a day job at 80 %, and two clients ─────────────────

async function sam() {
	const { page, ask } = await signUp("sam");
	const start = addDays(monday, -9 * 7);

	const job = await ask("POST", "/projects/", {
		name: "Northwind",
		color: "#5b8bd8",
		kind: "day_job",
		contract: {
			terms: [
				{
					effective_from: iso(start),
					schedule_type: "part_time",
					full_time_hours: 42,
					percentage: 0.8,
				},
			],
			holiday_country: "CH",
			holiday_subdivision: "ZH",
			vacation: {
				days_per_year: 25,
				carry_over: "all",
				opening_on: iso(start),
				opening_days: 9,
			},
		},
	});
	for (const [n, day] of workdays(start, today).entries()) {
		await workDay(ask, job.id, day, n, 408 + wobble(n, 24));
	}
	for (let n = 0; n < 4; n++) {
		await ask("POST", `/projects/${job.id}/absences`, {
			date: iso(addDays(monday, 7 + n)),
			type: "vacation",
		});
	}
	const minutes = now.getHours() * 60 + now.getMinutes();
	// Over at a quarter past twelve, before the timer that has run for 48 minutes began.
	if (minutes > 13 * 60 + 10) await session(ask, job.id, today, 8 * 60 + 34, 221);
	await ask("POST", `/projects/${job.id}/start`, {
		time: new Date(now.getTime() - 48 * 60_000).toISOString(),
	});
	await picture(page, `/project/${job.id}`, "balance", (p) =>
		p.getByRole("region", { name: "Where you stand" }),
	);

	for (const [name, color] of [
		["Spanish", "#4f9d8a"],
		["Field Notes", "#a78bca"],
		["Studio Kite", "#e08a6d"],
	])
		await ask("POST", "/projects/", { name, color });
	await atBothHours(page, `/project/${job.id}`);
}

/** Sam's clients, on an account of their own: what they show has nothing of the day job. */
async function clients() {
	const { page, ask } = await signUp("sam", "clients.example.com");
	const billed = {};
	const lastMonth = new Date(today.getFullYear(), today.getMonth() - 1, 1);
	const month = iso(lastMonth).slice(0, 7);
	const from = iso(new Date(today.getFullYear(), 0, 1));
	const days = workdays(lastMonth, new Date(today.getFullYear(), today.getMonth(), 1));
	// These clients, rates and sessions are also in api/scripts/sample_freelancer.py, which
	// writes them as a backup file for the sample report and is held to November 2026's
	// figures by test_api_reports.py. Change them in both.
	const owed = [
		{ name: "Studio Kite", rate: 9500, projects: ["Website", "Newsletter"], limit: 40 },
		{ name: "Harbour Books", rate: 8000, projects: ["Online shop"], limit: null },
	];
	for (const [c, client] of owed.entries()) {
		const { id } = await ask("POST", "/clients/", {
			name: client.name,
			contact_name: null,
			contact_email: null,
			currency: "EUR",
			rates: [{ effective_from: from, rate_minor: client.rate }],
		});
		billed[client.name] = id;
		for (const [p, name] of client.projects.entries()) {
			const project = await ask("POST", "/projects/", {
				name,
				color: ["#e08a6d", "#a78bca", "#4f9d8a"][c + p + c],
				kind: "freelance",
			});
			await ask("PUT", `/billing/projects/${project.id}?tz=${TIMEZONE}`, {
				client_id: id,
				terms: [{ effective_from: from, billable: true }],
				rewrite_past: true,
			});
			for (const [n, day] of days.entries()) {
				if (n % 5 !== c + p) continue;
				await session(ask, project.id, day, 18 * 60 + wobble(n, 20), 150 + 5 * wobble(n, 9));
			}
		}
		if (client.limit) {
			await ask("PUT", `/billing/budgets/clients/${id}`, {
				unit: "hours",
				period: "monthly",
				limit_hours: client.limit,
				limit_minor: null,
				starts_on: null,
				warn_at_percent: 80,
			});
		}
	}
	await picture(page, `/clients?month=${month}`, "clients", (p) =>
		p.getByRole("region", { name: "Studio Kite", exact: true }),
	);

	const { token } = await ask("POST", `/clients/${billed["Studio Kite"]}/links`, {
		first: iso(lastMonth),
		last: iso(new Date(today.getFullYear(), today.getMonth(), 0)),
		tz: TIMEZONE,
		show_amounts: true,
		show_entries: true,
		made_with: true,
	});
	await picture(await stranger(), `/r#${token}`, "report", (p) => p.locator("main > div"), {
		until: (p) => p.getByRole("listitem").nth(3),
	});
}

// ───────────────── Robin, whose employer reads the hours ─────────────────

async function robin() {
	const nora = await signUp("nora");
	const { page, ask } = await signUp("robin");
	const start = addDays(monday, -9 * 7);

	const { organisation } = await nora.ask("POST", "/organisations/", {
		name: "Northwind",
		timezone: TIMEZONE,
		holiday_country: "CH",
		holiday_subdivision: "ZH",
	});
	const org = `/organisations/${organisation.id}`;
	const invite = await nora.ask("POST", `${org}/invites`, { email: "robin@example.com" });
	await ask("POST", "/organisations/join", undefined, { "X-Invite-Token": invite.token });
	const project = await ask("POST", "/projects/", {
		name: "Customer support",
		color: "#5b8bd8",
		kind: "day_job",
		contract: {
			terms: [{ effective_from: iso(start), schedule_type: "full_time", full_time_hours: 40 }],
			holiday_country: "CH",
			holiday_subdivision: "ZH",
		},
	});
	const history = workdays(start, today);
	const days = history.filter((day) => day.getMonth() === today.getMonth());
	for (const [n, day] of history.entries()) {
		await workDay(ask, project.id, day, n, 483 + wobble(n, 22));
	}
	await ask("POST", `${org}/connect?tz=${TIMEZONE}`, {
		project_id: project.id,
		share_from: iso(start),
	});
	const [first] = await ask(
		"GET",
		`/beats/?project_id=${project.id}&date_filter=${iso(days[0])}&tz=${TIMEZONE}`,
	);
	await ask("PUT", "/beats/", { ...first, note: "Year-end returns" });
	// Something of Robin's own, which is on no page of the employer's.
	const own = await ask("POST", "/projects/", { name: "Choir", color: "#a78bca" });
	await session(ask, own.id, addDays(today, -1), 19 * 60, 90);

	await picture(
		page,
		`${org}/visible`,
		"employer",
		(p) => p.getByRole("region", { name: "Customer support", exact: true }),
		{ height: 470 },
	);
}

// ───────────────── An organisation of eight: what waits, and a month on paper ─────────────────

async function team() {
	const { people, org } = await madeUpOrganisation();
	const { page } = people.nora;
	const lastMonth = new Date(today.getFullYear(), today.getMonth() - 1, 1);
	const sheetOf = (name) => (p) =>
		p
			.getByRole("tabpanel")
			.getByRole("listitem")
			.filter({ hasText: name })
			.filter({ hasText: "Ask for changes" });
	await picture(page, `${org}?tab=approvals`, "approvals", (p) => p.getByRole("tabpanel"), {
		sizes: [
			{ suffix: "", width: 720, until: sheetOf("Ines") },
			// The first screen of a phone's page has no room for more.
			{ suffix: "-phone", width: 390, until: sheetOf("Mila") },
		],
	});

	// Without the head of the sheet, which names the firm: a month looks the same for
	// somebody who prints their own.
	const table = (p) =>
		p.getByRole("article", { name: /^Robin, Harbour/ }).locator(".overflow-x-auto");
	await picture(page, `${org}/record/month?month=${iso(lastMonth).slice(0, 7)}`, "paper", table, {
		sizes: [
			{ suffix: "", width: 860 },
			// Up to the end of a column, the breaks.
			{ suffix: "-phone", width: 424 },
		],
		until: (p) => table(p).getByRole("row", { name: /^\w+ 13\b/ }),
	});
}

/** The card a shared link shows, 1,200 or so wide as every reader of one wants it. */
async function preview() {
	const page = await browser.newPage({ viewport: { width: 1280, height: 640 } });
	await page.goto(`file://${PREVIEW}`);
	await page.evaluate(() => document.fonts.ready);
	const png = await page.screenshot();
	writeFileSync(PREVIEW.replace(/html$/, "png"), png);
	const jpg = fileURLToPath(new URL("../public/social-preview.jpg", import.meta.url));
	await write(jpg, png, "image/jpeg", 0.88);
}

mkdirSync(OUT, { recursive: true });
try {
	const runs = { alex, guitar, sam, clients, robin, team, preview };
	const only = process.argv[2];
	if (only && !(only in runs)) throw new Error(`No run is called ${only}.`);
	for (const run of only ? [runs[only]] : Object.values(runs)) await run();
} finally {
	await browser.close();
}
