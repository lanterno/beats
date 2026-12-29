/**
 * An organisation of eight made-up people to look at, on a copy of your own.
 *
 *   node scripts/made-up-organisation.mjs          # makes it, and says where it is
 *   node scripts/made-up-organisation.mjs --show   # and leaves two windows open on it
 *
 * It needs the web app and an API behind it with an empty database of its own, with no
 * mail set up (CLAUDE.md § Testing Strategy has the commands), and takes a few minutes. The eight sign up with a
 * passkey as anybody would and everything they do goes through the API's own routes, so
 * what is on the pages is what the product does. It refuses any address but this
 * computer's. With `--show` one window is the owner's and one an employee's, signed in
 * until they are closed: their passkeys are the browser's and go with it. The pictures of
 * an organisation on lifepete.com are of this one too (home-pictures.mjs).
 *
 * Three projects, each a client's work with contracts on it, and one nobody has a
 * contract on, where some of a day goes. Everybody's contract counts those hours too
 * but Mila's, which counts her own project alone. Three months of hours; days off
 * taken, booked and asked for; an adjustment; last month approved for one team, sent
 * back once and waiting elsewhere, the month before approved for everybody.
 */
import {
	API,
	APP,
	addDays,
	browser,
	iso,
	monday,
	session,
	signUp,
	TIMEZONE,
	today,
	wobble,
	workdays,
} from "./people.mjs";

for (const address of [APP, API]) {
	if (!["localhost", "127.0.0.1"].includes(new URL(address).hostname)) {
		throw new Error(`${address} is not this computer: made-up people stay on a copy of your own.`);
	}
}

const monthStart = (back) => new Date(today.getFullYear(), today.getMonth() - back, 1);
const [thisMonth, lastMonth, monthBefore, start] = [0, 1, 2, 3].map(monthStart);

/** Who is who. `hours` is the full week, `share` the part of it they work. */
const PEOPLE = [
	{ name: "nora", role: "owner" },
	{ name: "amir", role: "viewer" }, // keeps the books, and reads the record
	{ name: "lena", role: "manager", project: "Harbour Books", team: "Shop", share: 1 },
	{ name: "robin", project: "Harbour Books", team: "Shop", share: 1 },
	{ name: "tomas", project: "Harbour Books", team: "Shop", share: 0.6 },
	{ name: "ines", project: "Studio Kite", team: "Web", share: 0.8 },
	{ name: "jonas", project: "Studio Kite", team: "Web", share: 1 },
	{ name: "mila", project: "Northwind", team: "Web", share: 0.5 },
];
const COLORS = { "Harbour Books": "#e08a6d", "Studio Kite": "#a78bca", Northwind: "#5b8bd8" };
const FULL_WEEK = 40;

/** Makes it: the people by their names, and where the organisation is. */
export async function madeUpOrganisation() {
	const people = {};
	for (const person of PEOPLE) {
		const signedUp = await signUp(person.name, "lakeside.example.com");
		const display_name = person.name[0].toUpperCase() + person.name.slice(1);
		await signedUp.ask("PUT", "/account/name", { display_name });
		people[person.name] = { ...person, ...signedUp };
	}
	const { nora } = people;

	const { organisation } = await nora.ask("POST", "/organisations/", {
		name: "Lakeside Office",
		timezone: TIMEZONE,
		holiday_country: "CH",
		holiday_subdivision: "ZH",
	});
	const org = `/organisations/${organisation.id}`;
	for (const person of Object.values(people)) {
		if (person === nora) continue;
		const role = person.role ?? "member";
		const invite = await nora.ask("POST", `${org}/invites`, { email: person.email, role });
		await person.ask("POST", "/organisations/join", undefined, { "X-Invite-Token": invite.token });
	}
	for (const member of await nora.ask("GET", `${org}/members`)) {
		people[member.email.split("@")[0]].id = member.user_id;
	}

	const projects = {};
	for (const [name, color] of Object.entries(COLORS)) {
		projects[name] = await nora.ask("POST", `${org}/projects`, { name, color, kind: "day_job" });
	}
	const inside = await nora.ask("POST", `${org}/projects`, {
		name: "Team days",
		color: "#4f9d8a",
		kind: "side_project",
	});

	const staff = Object.values(people).filter((person) => person.project);
	for (const team of ["Shop", "Web"]) {
		const member_ids = staff.filter((person) => person.team === team).map((person) => person.id);
		await nora.ask("POST", `${org}/teams`, { name: team, member_ids });
	}

	// Who is away when: days taken in each of the months, one of them half.
	const taken = workdays(lastMonth, thisMonth);
	const earlier = workdays(monthBefore, lastMonth);
	const away = {
		robin: [
			{ day: taken[8], type: "vacation" },
			{ day: taken[9], type: "vacation" },
		],
		tomas: [{ day: taken[3], type: "sick" }],
		ines: [{ day: taken[11], type: "vacation", half_day: true }],
		jonas: [
			{ day: earlier[5], type: "vacation" },
			{ day: earlier[6], type: "vacation" },
		],
	};

	// The days on which somebody gave the team's own project some time.
	const teamTime = Object.fromEntries(staff.map((person) => [person.name, []]));
	for (const [p, person] of staff.entries()) {
		const project = projects[person.project];
		person.on = project.id;
		for (const id of [project.id, inside.id]) {
			await nora.ask("PUT", `${org}/projects/${id}/members/${person.id}`);
		}
		await nora.ask("PUT", `${org}/projects/${project.id}/members/${person.id}/contract`, {
			managed: true,
			reach: person.name === "mila" ? null : { from_day: null },
			contract: {
				terms: [
					{
						effective_from: iso(start),
						schedule_type: person.share === 1 ? "full_time" : "part_time",
						full_time_hours: FULL_WEEK,
						...(person.share === 1 ? {} : { percentage: person.share }),
					},
				],
				opening_balance_hours: [4.5, 0, -2, 1.25, 0, 0][p],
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

		for (const { day, type, half_day = false } of away[person.name] ?? []) {
			const asked = await person.ask("POST", `${org}/absence-requests`, {
				project_id: project.id,
				date: iso(day),
				type,
				half_day,
			});
			await nora.ask("POST", `${org}/absence-requests/${asked.id}/decision`, { approve: true });
		}
		const holidays = new Set();
		for (const year of new Set([start.getFullYear(), today.getFullYear()])) {
			const given = await person.ask("GET", `/projects/${project.id}/holidays?year=${year}`);
			for (const { date } of given) holidays.add(date);
		}
		const off = new Map((away[person.name] ?? []).map((a) => [iso(a.day), a]));

		const daily = (FULL_WEEK * person.share * 60) / 5;
		for (const [n, day] of workdays(start, today).entries()) {
			const absence = off.get(iso(day));
			if (holidays.has(iso(day)) || (absence && !absence.half_day)) continue;
			const k = n * 7 + p * 5;
			const minutes = Math.round(
				(absence ? daily / 2 : daily) + wobble(k, 25) + (p === 1 ? 12 : 0),
			);
			let clock = 8 * 60 + wobble(k + 1, 30);
			if (minutes < 330) {
				await session(person.ask, project.id, day, clock, minutes);
				continue;
			}
			const morning = 200 + wobble(k + 2, 25);
			await session(person.ask, project.id, day, clock, morning);
			clock += morning;
			// On some days the hour before lunch goes to the team's own project: no break.
			if (n % 9 === p) {
				await session(person.ask, inside.id, day, clock, 45);
				teamTime[person.name].push(day);
				clock += 45;
			}
			clock += 40 + wobble(k + 3, 10);
			const afternoon = Math.round((minutes - morning) * 0.6);
			await session(person.ask, project.id, day, clock, afternoon);
			clock += afternoon + 15;
			await session(person.ask, project.id, day, clock, minutes - morning - afternoon);
		}
	}

	// Overtime paid out on the 1st of last month, before anything is approved.
	const { robin, lena, ines } = people;
	await nora.ask("POST", `${org}/projects/${robin.on}/members/${robin.id}/adjustments`, {
		date: iso(lastMonth),
		kind: "delta",
		hours: -5,
		note: "Paid out",
	});

	async function submit(person, month) {
		return person.ask("POST", `${org}/timesheets`, { project_id: person.on, month: iso(month) });
	}
	function decide(sheet, decision) {
		return nora.ask("POST", `${org}/timesheets/${sheet.id}/decision`, decision);
	}
	for (const person of staff) {
		await decide(await submit(person, start), { approve: true });
		await decide(await submit(person, monthBefore), { approve: true });
		const sheet = await submit(person, lastMonth);
		if (person.team === "Shop") await decide(sheet, { approve: true });
		else if (person === ines) {
			const day = teamTime.ines.findLast((d) => d >= lastMonth && d < thisMonth);
			const date = day.toLocaleDateString("en-GB", { day: "numeric", month: "long" });
			await decide(sheet, { approve: false, comment: `Are the 45 minutes on ${date} right?` });
		}
	}

	// Still to be decided: a week off, the one after next.
	for (const day of workdays(addDays(monday, 14), addDays(monday, 21))) {
		await lena.ask("POST", `${org}/absence-requests`, {
			project_id: lena.on,
			date: iso(day),
			type: "vacation",
			half_day: false,
		});
	}

	return { people, org };
}

if (import.meta.main) {
	const { people, org } = await madeUpOrganisation();
	const { nora, robin } = people;
	const month = iso(lastMonth).slice(0, 7);
	console.log(`Lakeside Office, eight people: ${APP}${org}`);
	console.log(`Its record:  ${APP}${org}/record?month=${month}`);
	console.log(`To print:    ${APP}${org}/record/month?month=${month}`);
	if (process.argv.includes("--show")) {
		await nora.page.goto(`${APP}${org}/record?month=${month}`);
		await robin.page.goto(`${APP}/project/${robin.on}`);
		for (const person of Object.values(people)) {
			if (person !== nora && person !== robin) await person.page.context().close();
		}
		await Promise.all([nora, robin].map(({ page }) => page.waitForEvent("close", { timeout: 0 })));
	}
	await browser.close();
}
