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
