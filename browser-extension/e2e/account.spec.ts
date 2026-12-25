/**
 * The connected half against a real API, so that what the unit tests' small
 * server answers is not taken on trust. Skipped without one: the README says
 * how to run it.
 */
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { expect, test } from "./extension.ts";

const API = process.env.LIFEPETE_API_URL ?? "";

// A build whose access to the API is granted at install: the browser's own
// question about it cannot be answered from here.
test.use({ build: "dist/e2e" });
test.skip(!process.env.JWT_SECRET || !API, "needs a running API");

/** The person's own session, in the web app's place. */
function signIn() {
	const minted = execFileSync("uv", ["run", "python", "scripts/e2e_session.py"], {
		cwd: resolve(import.meta.dirname, "../../api"),
		encoding: "utf8",
		// The script loads the API's settings, which insist on this one.
		env: { FORWARDED_ALLOW_IPS: "127.0.0.1", ...process.env },
	});
	const { token } = JSON.parse(minted) as { token: string };
	const call = async <T>(method: string, path: string, body = {}): Promise<T> => {
		const answer = await fetch(`${API}${path}`, {
			method,
			headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
			body: method === "POST" ? JSON.stringify(body) : undefined,
		});
		expect(answer.ok, `${method} ${path}: ${answer.status}`).toBe(true);
		// A delete answers with nothing.
		return JSON.parse((await answer.text()) || "null") as T;
	};
	return { call, token };
}

interface Beat {
	project_id: string;
	start: string;
	end: string | null;
}

test("connects, brings its time in, runs the account's timer, and is let go", async ({
	extension,
}) => {
	const { call: web } = signIn();
	const timer = () =>
		web<{ isBeating: boolean; project?: { name: string }; since?: string }>(
			"GET",
			"/api/timer/status",
		);
	const name = `Tracked before ${Date.now()}`;

	// Before the account: one session in the browser, and one under the name of
	// a project the account already has.
	const popup = await extension.open("popup");
	await popup.getByLabel("Project name").fill(name);
	await popup.getByRole("button", { name: "Start" }).click();
	await popup.getByRole("button", { name: "New project" }).click();
	await popup.getByLabel("Project name").fill("e2e project");
	await popup.getByRole("button", { name: "Add" }).click();
	await popup.getByRole("button", { name: "Start e2e project" }).click();
	await popup.getByRole("button", { name: "Stop", exact: true }).click();
	await expect(popup.getByRole("region", { name: "Today" }).getByRole("listitem")).toHaveCount(2);

	const options = await extension.open("options");
	await options.getByText("Type a code instead").click();
	await options.getByLabel("Pairing code").fill("AAAAAA");
	await options.getByRole("button", { name: "Use the code" }).click();
	await expect(options.getByRole("alert")).toContainText("wrong or has run out");

	const { code } = await web<{ code: string }>("POST", "/api/device/pair/code");
	await options.getByLabel("Pairing code").fill(code.toLowerCase());
	await options.getByRole("button", { name: "Use the code" }).click();
	await expect(options.getByRole("heading", { name: "Connected" })).toBeVisible();

	const row = (text: string) => options.getByRole("listitem").filter({ hasText: text });
	await expect(row(name)).toContainText("as a new project");
	await expect(row("e2e project")).toContainText("into your E2E Project");
	await options.getByRole("button", { name: "Bring it in" }).click();
	await expect(options.getByRole("heading", { name: /^Bring in/ })).toBeHidden();

	const projects = await web<{ id: string; name: string }[]>("GET", "/api/projects/");
	expect(projects.filter((p) => p.name.toLowerCase() === "e2e project")).toHaveLength(1);
	const made = projects.find((p) => p.name === name);
	const beats = await web<Beat[]>("GET", `/api/beats/?project_id=${made?.id}`);
	expect(beats).toHaveLength(1);
	expect(beats[0]?.end).not.toBeNull();

	// The timer is now the account's.
	const list = popup.getByRole("region", { name: "Projects" });
	await expect(popup.getByText("Kept in your account")).toBeVisible();
	await list.getByRole("button", { name: `Start ${name}` }).click();
	await expect.poll(async () => (await timer()).project?.name).toBe(name);
	await list.getByRole("button", { name: "Start E2E Project" }).click();
	await expect.poll(async () => (await timer()).project?.name).toBe("E2E Project");
	await expect.poll(extension.badge).toBe("0m");
	await popup.getByRole("button", { name: "Stop", exact: true }).click();
	await expect.poll(async () => (await timer()).isBeating).toBe(false);
	await expect(popup.getByRole("region", { name: "Today" })).toContainText(name);

	// One started on another device is there when the popup opens.
	const begun = Date.now() - 30 * 60_000;
	await web("POST", `/api/projects/${made?.id}/start`, { time: new Date(begun).toISOString() });
	await popup.reload();
	await expect(popup.getByRole("region", { name: "Timer" })).toContainText(name);
	// And its start can be moved, which the API takes for the session it is.
	await popup.getByRole("button", { name: "Started earlier?" }).click();
	await popup.getByRole("slider", { name: "Started at" }).press("ArrowLeft");
	await popup.getByRole("button", { name: "Save" }).click();
	await expect.poll(async () => Date.parse((await timer()).since ?? "")).toBe(begun - 6 * 60_000);
	await popup.getByRole("button", { name: "Stop", exact: true }).click();
	await expect.poll(async () => (await timer()).isBeating).toBe(false);

	// A session of last week is there to look back at, and can be ended earlier.
	const day = new Date();
	day.setDate(day.getDate() - ((day.getDay() + 6) % 7) - 7);
	const [start, end] = [9, 12].map((hour) => new Date(day.setHours(hour, 0, 0, 0)).toISOString());
	const { id } = await web<{ id: string }>("POST", "/api/beats/", {
		project_id: made?.id,
		start,
		end,
	});
	await popup.reload();
	const weeks = popup.getByRole("region", { name: "Weeks" });
	await weeks.getByRole("button", { name: /^Last week/ }).click();
	await weeks.getByRole("button", { name: /^Monday: / }).click();
	await weeks.getByRole("button", { name: new RegExp(`^Change ${name}`) }).click();
	await weeks.getByRole("slider", { name: "Ended at" }).press("ArrowLeft");
	await weeks.getByRole("button", { name: "Save" }).click();
	const ended = async () => Date.parse((await web<Beat>("GET", `/api/beats/${id}`)).end ?? "");
	await expect.poll(ended).toBe(Date.parse(end ?? "") - 60_000);

	// And a timer left on since yesterday, which no list of the API's names, can be deleted.
	const left = new Date(Date.now() - 20 * 3_600_000).toISOString();
	await web("POST", `/api/projects/${made?.id}/start`, { time: left });
	await popup.reload();
	await popup.getByRole("button", { name: "Correct it" }).click();
	await popup.getByRole("button", { name: "Delete it" }).click();
	await expect.poll(async () => (await timer()).isBeating).toBe(false);

	// Revoked in Settings: the browser says so, and keeps time by itself again.
	const devices = await web<{ device_id: string; device_name: string; app: string }[]>(
		"GET",
		"/api/device/registrations",
	);
	const ours = devices.find((d) => d.device_name.startsWith("Chrome"));
	expect(ours?.app).toBe("browser_extension");
	for (const d of devices) await web("DELETE", `/api/device/registrations/${d.device_id}`);
	await popup.reload();
	await expect(popup.getByRole("alert")).toContainText("disconnected");
	await expect(popup.getByText("Kept in this browser")).toBeVisible();
});

test("connects with a click in the web app, and not when that is closed", async ({ extension }) => {
	const web = process.env.LIFEPETE_WEB_URL ?? "";
	test.skip(!web, "needs the web app's dev server");
	const { token } = signIn();
	const app = await extension.context.newPage();
	await app.goto(web);
	await app.evaluate((value) => localStorage.setItem("beats_session_token", value), token);
	await app.close();

	const options = await extension.open("options");
	const ask = async () => {
		const opened = extension.context.waitForEvent("page");
		await options.getByRole("button", { name: "Connect" }).click();
		return opened;
	};
	await (await ask()).close();
	await expect(options.getByRole("alert")).toContainText("Nothing was connected");

	await (await ask()).getByRole("button", { name: "Connect", exact: true }).click();
	await expect(options.getByRole("heading", { name: "Connected" })).toBeVisible();
});
