/**
 * What only shows on a bad day, or after a press: the sentence Today opens
 * on, a review read on a phone, and what a lookup finds.
 */

import { expect, type Page, type Route, test } from "@playwright/test";
import type { AccountMatch, PlanState } from "@/shared/api/schema";
import { inaccessible, open, settled, sticksOut } from "./backoffice";
import { ACCOUNT, AWAY, busy, NOW, outage, quiet } from "./days";

test.describe("Today opens on", () => {
	const title = "h1";

	test("nothing, on a quiet day, with the figures behind it", async ({ page }) => {
		await open(page, quiet, "/");
		await expect(page.locator(title)).toHaveText("The product is running fine.");
		await expect(page.getByText("Up 99.97% over the last day, and 2 of")).toBeVisible();
	});

	test("what is failing, in an outage, with the queue away", async ({ page }) => {
		await open(page, outage, "/");
		await expect(page.locator(title)).toHaveText("api.example.com is failing its uptime checks.");
		await expect(page.getByText("47.2% of requests failed in the last hour.")).toBeVisible();
		await expect(page.getByRole("link", { name: "Read the runbook" })).toHaveAttribute(
			"href",
			"/runbooks/uptime",
		);
		// The rest of the page stands without the queue.
		await expect(page.locator("h2").first()).toHaveText("Health");
		await expect(page.getByRole("link", { name: "Publish an update" })).toBeVisible();
	});

	test("the check that did not answer, on a day that is otherwise quiet", async ({ page }) => {
		const day = { ...quiet, reads: { ...quiet.reads, "/api/operator/status": AWAY } } as const;
		await open(page, day, "/");
		await expect(page.locator(title)).toHaveText("One check did not answer: the status page.");
	});

	test("nothing no longer, once its answers have aged", async ({ page }) => {
		await open(page, quiet, "/");
		await expect(page.locator(title)).toHaveText("The product is running fine.");
		// The API stops answering while the page stays open.
		await page.unroute("**/api/operator/**");
		await page.route("**/api/operator/**", (route) => route.abort());
		await page.clock.setFixedTime(new Date(NOW.getTime() + 3 * 60_000));
		await expect(page.locator(title)).not.toHaveText("The product is running fine.", {
			timeout: 40_000,
		});
	});
});

test.describe("a review on a phone", () => {
	test.use({ viewport: { width: 360, height: 800 } });

	test("shows what will change above the button that does it", async ({ page }) => {
		await open(page, quiet, `/review/account.erase/${ACCOUNT}`);
		const changes = await page
			.getByRole("heading", { name: "What will change", exact: true })
			.boundingBox();
		const button = await page.getByRole("button", { name: "Queue this erasure" }).boundingBox();
		expect(changes?.y).toBeLessThan(button?.y ?? 0);
		await expect(page.getByText("Runs from 2026-12-29 12:00 UTC")).toBeVisible();
	});

	test("gives a job that waits already its own day", async ({ page }) => {
		await open(page, busy, `/review/account.erase/${ACCOUNT}`);
		await expect(page.getByText("This is already queued.")).toBeVisible();
		await expect(page.getByText("Runs from 2026-12-28 12:00 UTC")).toBeVisible();
	});

	test("does not say when, while nothing has told it", async ({ page }) => {
		await open(page, outage, `/review/account.erase/${ACCOUNT}`);
		const when = page.locator("dl > div", { has: page.locator("dt", { hasText: /^When$/ }) });
		await expect(when.locator("dd")).toHaveText("—");
		await expect(page.getByRole("button", { name: "Queue this erasure" })).toBeDisabled();
	});
});

test.describe("an act", () => {
	/** Queues an erasure from its review, on an API that answers so. */
	const queue = async (page: Page, answer: (route: Route) => Promise<void>) => {
		await open(page, quiet, `/review/account.erase/${ACCOUNT}`);
		await page.route("**/commands/account.erase", answer);
		await page.getByRole("textbox").fill("maya@example.com");
		await page.getByRole("button", { name: "Queue this erasure" }).click();
	};

	test("is sent as it was reviewed, and what came of it takes the button's place", async ({
		page,
	}) => {
		let sent: unknown;
		await queue(page, (route) => {
			sent = route.request().postDataJSON();
			const job = { run_after: "2026-12-29T12:00:00+00:00" };
			return route.fulfill({ json: { queued: true, job } });
		});
		await expect(page.locator("h1")).toHaveText("Queued. It runs when its window ends.");
		await expect(page.getByText("Queued, runs from 2026-12-29 12:00 UTC")).toBeVisible();
		await expect(page.getByRole("group", { name: "What happened" })).toBeFocused();
		expect(sent).toEqual({ args: { user_id: ACCOUNT }, confirmation: "maya@example.com" });
	});

	test("that was refused is reviewed again, on what stands now", async ({ page }) => {
		let again: Promise<unknown> | undefined;
		await queue(page, (route) => {
			again = page.waitForRequest(/account\.erase\/preview$/);
			const refusal = { detail: "Queued by somebody else", code: "JOB_ALREADY_QUEUED" };
			return route.fulfill({ status: 409, json: refusal });
		});
		await expect(page.getByText("Queued by somebody else")).toBeVisible();
		await again;
		await expect(page.getByText("Nothing has happened yet.")).toBeVisible();
	});

	test("whose answer was lost is not said to have done nothing", async ({ page }) => {
		await queue(page, (route) => route.abort());
		await expect(page.locator("h1")).toHaveText("This may have happened all the same.");
		await expect(page.getByText("Nothing has happened yet.")).toHaveCount(0);
		await expect(page.getByRole("link", { name: "Jobs and windows" }).last()).toBeVisible();
	});
});

test.describe("an answer to the plan", () => {
	const read = busy.reads["/api/operator/plan"] as PlanState;
	/** The plan as it reads once `answer` was given to the store's step. */
	const answered = (answer: string | null) => ({
		...read,
		asked: read.asked.map((one) => (one.step === "store" ? { ...one, answer } : one)),
	});

	test("is kept where it is pressed, and can be taken back", async ({ page }) => {
		const sent: unknown[] = [];
		await open(page, busy, "/plan");
		await expect(page.locator("h1")).toHaveText("One thing waits for you, 35 minutes.");
		await page.route("**/commands/plan.answer", async (route) => {
			const { args } = route.request().postDataJSON();
			sent.push(args);
			await page.route("**/api/operator/plan", (r) => r.fulfill({ json: answered(args.answer) }));
			await route.fulfill({ json: { queued: false } });
		});
		await page.getByText("Send the timer to the store").first().click();
		await page.getByRole("button", { name: "Not this week" }).click();
		await expect(page.locator("h1")).toHaveText("Nothing waits for you.");
		await expect(page.getByText("You said: Not this week").first()).toBeVisible();

		await page.getByRole("button", { name: "Take it back (Send the timer to the store)" }).click();
		await expect(page.locator("h1")).toHaveText("One thing waits for you, 35 minutes.");
		const step = { step: "store", seen: "a07e4419d2c6b85f" };
		expect(sent).toEqual([
			{ ...step, answer: "later" },
			{ ...step, answer: null },
		]);
	});

	test("that was refused says why, and the step waits on", async ({ page }) => {
		await open(page, busy, "/plan");
		const refusal = { detail: "The plan changed since this page was opened", code: "PLAN_MOVED" };
		await page.route("**/commands/plan.answer", (r) => r.fulfill({ status: 409, json: refusal }));
		await page.getByText("Send the timer to the store").first().click();
		await page.getByRole("button", { name: "It is out" }).click();
		await expect(page.getByRole("alert").filter({ hasText: refusal.detail })).toBeVisible();
		await expect(page.locator("h1")).toHaveText("One thing waits for you, 35 minutes.");
	});

	test("that nothing came back for says so, with the plan still there", async ({ page }) => {
		await open(page, busy, "/plan");
		await page.getByText("Send the timer to the store").first().click();
		await page.route("**/api/operator/**", (route) => route.abort());
		await page.clock.setFixedTime(new Date(NOW.getTime() + 60_000));
		await page.getByRole("button", { name: "It is out" }).click();
		await expect(page.getByRole("alert").filter({ hasText: "No answer came back" })).toBeVisible();
		// The read after it fails too, and takes neither away.
		await expect(page.getByText("It has not answered since.")).toBeVisible({ timeout: 20_000 });
		await expect(page.getByRole("alert").filter({ hasText: "No answer came back" })).toBeVisible();
	});
});

for (const width of [360, 1440]) {
	test(`what a lookup finds, ${width} px wide`, async ({ page }) => {
		await page.setViewportSize({ width, height: 800 });
		const match: AccountMatch = {
			id: ACCOUNT,
			email: "a.name.with.some.length@a-department.a-company.example",
			proved: true,
			proved_at: "2026-10-01T09:00:00Z",
			removed_at: null,
			created_at: "2026-10-01T09:00:00Z",
			last_seen_on: "2026-12-21",
			suspended: false,
			finished: true,
		};
		const problems = await open(page, busy, "/people", {
			matches: [
				match,
				{
					...match,
					id: "6730f1a2b3c4d5e6f7a8b9c1",
					proved: false,
					proved_at: null,
					finished: false,
				},
			],
		});
		await page.getByLabel("Exact address or account id").fill(match.email);
		await page.getByRole("button", { name: "Find this account" }).click();
		await expect(page.getByRole("link", { name: "Open this account" })).toHaveCount(2);
		// A row of the table, which on a phone is a card.
		await expect(
			page
				.getByRole(width === 360 ? "listitem" : "row")
				.filter({ hasText: /Only typed.*Never finished/ }),
		).toBeVisible();
		await settled(page);
		expect(await inaccessible(page)).toEqual([]);
		expect(await sticksOut(page)).toEqual([]);
		expect(problems).toEqual([]);
	});
}

test("the menu fits a small laptop, and marks where an account was opened from", async ({
	page,
}) => {
	await page.setViewportSize({ width: 1280, height: 800 });
	await open(page, busy, `/accounts/${ACCOUNT}`);
	const menu = page.getByRole("navigation", { name: "Back office" });
	await expect(menu.getByRole("link", { name: "People" })).toHaveAttribute("aria-current", "page");
	await expect(menu.getByRole("button", { name: "Records" })).toBeInViewport({ ratio: 1 });
});

test("the menu of a phone opens over the page, and a page picked in it closes it", async ({
	page,
}) => {
	await page.setViewportSize({ width: 360, height: 640 });
	await open(page, busy, "/");
	const button = page.getByRole("button", { name: /^Menu/ });
	const menu = page.getByRole("navigation", { name: "Back office" });
	await expect(menu).toBeHidden();
	await button.click();
	await expect(menu).toBeVisible();
	expect(await inaccessible(page)).toEqual([]);
	expect(await sticksOut(page)).toEqual([]);
	await page.keyboard.press("Escape");
	await expect(menu).toBeHidden();
	await expect(button).toBeFocused();

	// The last of the pages is reached on a small phone too.
	await button.click();
	await menu.getByRole("button", { name: "Records" }).click();
	await menu.getByRole("link", { name: "Who can get in" }).click();
	await expect(page).toHaveURL("/access");
	await expect(page).toHaveTitle(/^Who can get in/);
	await expect(menu).toBeHidden();
});

test.describe("what is the operator's to do", () => {
	test("is one count in the menu and on the list, and an old link leads to it", async ({
		page,
	}) => {
		await open(page, busy, "/queue");
		await expect(page).toHaveURL("/");
		await expect(page.getByRole("link", { name: "Today" }).first()).toHaveText(/4/);
		const list = page.locator("section", {
			has: page.getByRole("heading", { name: "Yours to do" }),
		});
		// The plan's step stands after them, and has a count of its own.
		await expect(list.getByRole("listitem")).toHaveCount(5);
		await list.getByRole("link", { name: "Open the step" }).click();
		await expect(page.locator("details[open]")).toHaveCount(1);
	});
});
