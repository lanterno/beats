/**
 * Takes the pictures of the home page, of made-up people in the real app.
 *
 *   node scripts/home-pictures.mjs            # the app on http://localhost:8080
 *
 * It needs the web app and an API behind it with an empty database of its own
 * (CLAUDE.md § Testing Strategy has the commands), with no mail set up. Four people
 * sign up with a passkey as anybody would, their history is written through the API's
 * own routes, and the pages are photographed. Nothing here reaches the database, so a
 * picture can only show what the app shows.
 *
 * Run it on a working day, after lunch: the timer in the picture has run since then.
 * It writes `client/pages/homepage/pictures/*.webp`, each once wide and once for a phone,
 * and `public/social-preview.jpg` with `docs/images/social-preview.png`, both drawn from
 * `docs/images/social-preview.html`. Never a .png under `public/` or `client/`: the
 * service worker stores each on every installed copy of the app.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import {
	APP,
	addDays,
	browser,
	iso,
	monday,
	now,
	session,
	signUp,
	TIMEZONE,
	today,
	wobble,
	workDay,
	workdays,
} from "./people.mjs";

const OUT = fileURLToPath(new URL("../client/pages/homepage/pictures/", import.meta.url));
const PREVIEW = fileURLToPath(new URL("../../docs/images/social-preview.html", import.meta.url));

/** The widths the app is photographed at: a column of the page, and a phone. */
const SIZES = [
	{ suffix: "", width: 720 },
	{ suffix: "-phone", width: 390 },
];

/** Photographs what `find` answers, with a little of the sky around it, once `prepare` is done. */
async function picture(page, path, name, find, { height, sizes = SIZES, prepare } = {}) {
	for (const { suffix, width } of sizes) {
		await page.setViewportSize({ width, height: 2400 });
		await page.goto(`${APP}${path}`);
		await prepare?.(page);
		const target = find(page);
		await target.waitFor();
		// The bar at the top of a narrow page floats over what is under it.
		await page.addStyleTag({ content: "header { visibility: hidden }" });
		await page.waitForLoadState("networkidle");
		await page.evaluate(() => document.fonts.ready);
		const box = await target.boundingBox();
		const edge = 12;
		const png = await page.screenshot({
			fullPage: true,
			clip: {
				x: Math.max(0, box.x - edge),
				y: box.y - edge,
				width: Math.min(width, box.width + 2 * edge),
				height: Math.min(height ?? Number.POSITIVE_INFINITY, box.height + 2 * edge),
			},
		});
		await write(`${OUT}${name}${suffix}.webp`, png, "image/webp", 0.86);
	}
}

/** Playwright writes no webp, and a canvas does. */
async function write(file, png, type, quality) {
	const page = await browser.newPage();
	const [data, width, height] = await page.evaluate(
		async ([source, type, quality]) => {
			const image = new Image();
			image.src = source;
			await image.decode();
			const canvas = document.createElement("canvas");
			canvas.width = image.naturalWidth;
			canvas.height = image.naturalHeight;
			canvas.getContext("2d").drawImage(image, 0, 0);
			return [canvas.toDataURL(type, quality).split(",")[1], canvas.width, canvas.height];
		},
		[`data:image/png;base64,${png.toString("base64")}`, type, quality],
	);
	await page.close();
	const bytes = Buffer.from(data, "base64");
	writeFileSync(file, bytes);
	console.log(
		`${file.split("/").pop()}  ${width}×${height}  ${Math.round(bytes.length / 1024)} KB`,
	);
}

// ───────────────── Alex: a job, a course, a guitar and a podcast ─────────────────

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
	// The day of the week, the hour it began and its minutes.
	for (const [project, day, hour, minutes] of [
		[guitar, 0, 19, 40],
		[spanish, 1, 19, 90],
		[guitar, 2, 20, 35],
		[spanish, 3, 19, 45],
		[guitar, 4, 19, 70],
		[podcast, 5, 10, 200],
		[guitar, 5, 17, 50],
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
	if (minutes > 14 * 60) await session(ask, job.id, today, 8 * 60 + 34, 221);
	await ask("POST", `/projects/${job.id}/start`, {
		time: new Date(now.getTime() - 48 * 60_000).toISOString(),
	});
	await picture(page, `/project/${job.id}`, "balance", (p) =>
		p.getByRole("region", { name: "Where you stand" }),
	);

	const lastMonth = new Date(today.getFullYear(), today.getMonth() - 1, 1);
	const month = iso(lastMonth).slice(0, 7);
	const from = iso(new Date(today.getFullYear(), 0, 1));
	const days = workdays(lastMonth, new Date(today.getFullYear(), today.getMonth(), 1));
	// These clients, rates and sessions are also in api/scripts/sample_freelancer.py, which
	// writes them as a backup file for the sample report and is held to November 2026's
	// figures by test_api_reports.py. Change them in both.
	const clients = [
		{ name: "Studio Kite", rate: 9500, projects: ["Website", "Newsletter"], limit: 40 },
		{ name: "Harbour Books", rate: 8000, projects: ["Online shop"], limit: null },
	];
	for (const [c, client] of clients.entries()) {
		const { id } = await ask("POST", "/clients/", {
			name: client.name,
			contact_name: null,
			contact_email: null,
			currency: "EUR",
			rates: [{ effective_from: from, rate_minor: client.rate }],
		});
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
	const only = process.argv[2];
	if (!only || only === "alex") await alex();
	if (!only || only === "sam") await sam();
	if (!only || only === "robin") await robin();
	if (!only || only === "preview") await preview();
} finally {
	await browser.close();
}
