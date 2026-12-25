import { expect, test } from "@playwright/test";
import { inaccessible, open, sticksOut } from "./backoffice";
import { AWAY, busy, NOW } from "./days";

test.use({ viewport: { width: 360, height: 800 } });

/** On the day it is needed it is needed at once, and from a phone. */
test("sign-ups are slowed in three presses, with nothing typed", async ({ page }) => {
	await open(page, busy, "/trust");
	let sent: { args: Record<string, unknown> } | undefined;
	await page.route("**/commands/control.set", (route) => {
		sent = route.request().postDataJSON();
		return route.fulfill({ json: { id: "1", before: { set: false }, after: { set: true } } });
	});

	await page.getByRole("link", { name: "Slow or pause all sign-ups" }).click();
	const act = page.getByRole("button", { name: "Set this control" });
	// Left out, the ceiling would be a pause: nothing goes before it is chosen.
	await expect(act).toBeDisabled();
	await page.getByRole("button", { name: "20 an hour" }).click();
	await expect(act).toBeEnabled();
	expect(await inaccessible(page)).toEqual([]);
	expect(await sticksOut(page)).toEqual([]);
	await act.click();

	await expect(page.getByRole("heading", { level: 1 })).toHaveText(/Done/);
	const hours = (Date.parse(String(sent?.args.until)) - NOW.getTime()) / 3_600_000;
	expect(Math.round(hours)).toBe(4);
	expect(sent?.args).toMatchObject({ name: "signups", value: 20, reason: "Many people at once" });
	expect(sent?.args).not.toHaveProperty("network");
});

/** What reads the sign-ups goes over much of the database, and may be what fails that day. */
test("the switches are there while the figures above them are not", async ({ page }) => {
	await open(page, { ...busy, reads: { ...busy.reads, "/api/operator/abuse": AWAY } }, "/trust");
	await expect(page.getByText("That didn't work.")).toBeVisible();
	await expect(page.getByRole("link", { name: "Slow or pause" })).toBeVisible();
	expect(await inaccessible(page)).toEqual([]);
	expect(await sticksOut(page)).toEqual([]);
});
