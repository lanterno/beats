import { readFile } from "node:fs/promises";
import { expect, test } from "./extension.ts";

test("tracks with no account, and asks no server for anything", async ({ extension }) => {
	const asked: string[] = [];
	extension.context.on("request", (request) => {
		if (!request.url().startsWith("chrome-extension://")) asked.push(request.url());
	});

	const popup = await extension.open("popup");
	await popup.getByLabel("Project name").fill("Writing");
	await popup.getByRole("button", { name: "Start" }).click();
	const timer = popup.getByRole("region", { name: "Timer" });
	await expect(timer).toContainText("Writing");
	await expect(timer.getByRole("timer")).toHaveText(/^0:00:0[1-9]$/);
	await expect.poll(extension.badge).toBe("0m");

	// The popup goes with the first click elsewhere. The timer does not.
	await popup.close();
	const again = await extension.open("popup");
	await expect(again.getByRole("timer")).toHaveText(/^0:00:/);
	await again.getByRole("button", { name: "Stop", exact: true }).click();
	await expect(again.getByRole("region", { name: "Today" })).toContainText("Writing");
	await expect.poll(extension.badge).toBe("");

	expect(asked).toEqual([]);
});

test("has its key from the start, one the browser does not keep for itself", async ({
	extension,
}) => {
	const options = await extension.open("options");
	await expect(options.getByText("starts the last project, or stops the timer")).toContainText(
		"Alt+Shift+K",
	);
});

test("switches with one click, and says what it will not do", async ({ extension }) => {
	const popup = await extension.open("popup");
	await popup.getByLabel("Project name").fill("Writing");
	await popup.getByRole("button", { name: "Start" }).click();
	const add = async (name: string) => {
		await popup.getByRole("button", { name: "New project" }).click();
		await popup.getByLabel("Project name").fill(name);
		await popup.getByRole("button", { name: "Add" }).click();
	};
	await add("Code");
	await popup.getByRole("button", { name: "Start Code" }).click();
	await expect(popup.getByRole("region", { name: "Timer" })).toContainText("Code");
	await expect(popup.getByRole("button", { name: "Stop Code" })).toBeVisible();

	await add("code");
	await expect(popup.getByRole("alert")).toContainText("already have a project");
});

test("puts right a timer left on overnight, and opens an earlier day", async ({ extension }) => {
	const popup = await extension.open("popup");
	// Noon, so that no run of this test is near a change of day.
	const noon = new Date().setHours(12, 0, 0, 0);
	const hour = 3_600_000;
	const monday = noon - ((new Date(noon).getDay() + 6) % 7) * 24 * hour;
	await popup.evaluate(
		([from, lastWeek, h]) =>
			chrome.storage.local.set({
				local: {
					projects: [{ id: "p", name: "Writing", color: "#3e8e50", archived: false }],
					sessions: [{ id: "s", projectId: "p", start: lastWeek, end: lastWeek + 3 * h }],
					running: { projectId: "p", start: from },
				},
			}),
		[Date.now() - 16 * hour, monday - 7 * 24 * hour, hour] as const,
	);
	await popup.reload();

	const left = popup.getByRole("region", { name: "Left on?" });
	await expect(left).toContainText("On for 16h");
	await left.getByRole("button", { name: "Correct it" }).click();
	await left.getByRole("slider", { name: "Ended at" }).press("Home");
	for (let i = 0; i < 11; i++) await left.getByRole("slider").press("ArrowRight");
	await left.getByRole("button", { name: "Save" }).click();
	await expect(left).toBeHidden();
	await expect(popup.getByRole("region", { name: "Timer" })).toContainText("nothing running");

	const weeks = popup.getByRole("region", { name: "Weeks" });
	await weeks.getByRole("button", { name: /^Last week/ }).click();
	await expect(weeks.getByRole("list", { name: "Hours per project" })).toContainText("Writing");
	await weeks.getByRole("button", { name: "Monday: 3h" }).click();
	await weeks.getByRole("button", { name: /^Change Writing/ }).click();
	await weeks.getByRole("slider", { name: "Ended at" }).press("ArrowLeft");
	await weeks.getByRole("button", { name: "Save" }).click();
	await expect(weeks).toContainText("2h 59m");
	await weeks.getByRole("button", { name: /^Change Writing/ }).click();
	await weeks.getByRole("button", { name: "Delete" }).click();
	await weeks.getByRole("button", { name: "Delete" }).click();
	await expect(weeks.getByRole("button", { name: "Monday: 0m" })).toBeDisabled();
});

test("gives the sessions back as a file, and deletes them when told", async ({ extension }) => {
	const popup = await extension.open("popup");
	await popup.getByLabel("Project name").fill("Writing");
	await popup.getByRole("button", { name: "Start" }).click();
	await popup.getByRole("button", { name: "Stop", exact: true }).click();

	const options = await extension.open("options");
	const saved = options.waitForEvent("download");
	await options.getByRole("button", { name: "Download as CSV" }).click();
	const csv = await readFile(await (await saved).path(), "utf8");
	expect(csv.split("\r\n")[1]).toMatch(/^\d{4}-\d\d-\d\d,Writing,.+Z,.+Z,0$/);

	await options.getByRole("button", { name: "Delete…" }).click();
	await options.getByRole("button", { name: "Delete everything" }).click();
	await expect(popup.getByText("What are you working on?")).toBeVisible();
});

test("goes on after a pause", async ({ extension }) => {
	const popup = await extension.open("popup");
	await popup.getByLabel("Project name").fill("Writing");
	await popup.getByRole("button", { name: "Start" }).click();
	await popup.getByRole("button", { name: "Pause" }).click();
	const timer = popup.getByRole("region", { name: "Timer" });
	await expect(timer).toContainText("paused at");
	await expect.poll(extension.badge).toBe("");
	await popup.reload();
	await timer.getByRole("button", { name: "Go on with Writing" }).click();
	await expect(timer.getByRole("button", { name: "Pause" })).toBeVisible();
});

test("moves a late start earlier", async ({ extension }) => {
	const popup = await extension.open("popup");
	await popup.getByLabel("Project name").fill("Writing");
	await popup.getByRole("button", { name: "Start" }).click();
	const timer = popup.getByRole("region", { name: "Timer" });
	await timer.getByRole("button", { name: "Started earlier?" }).click();
	const card = popup.getByRole("region", { name: "Started earlier?" });
	await card.getByRole("slider", { name: "Started at" }).press("ArrowLeft");
	await card.getByRole("button", { name: "Save" }).click();
	await expect(card).toBeHidden();
	await expect(timer.getByRole("timer")).toContainText("0:06:");
});
