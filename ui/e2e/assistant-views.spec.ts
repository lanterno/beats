import { type APIRequestContext, expect, type Page, test } from "@playwright/test";

/**
 * What an assistant's client draws beside an answer (docs/mcp.md § Views), from the server's
 * own page and figures, in a frame that lets it load as little as a client does. No unit test
 * sees that the two still fit.
 */
const API = "http://localhost:7999";
const CSP =
	"default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'none'";

async function session(page: Page): Promise<Record<string, string>> {
	await page.goto("/app");
	const token = await page.evaluate(() => localStorage.getItem("beats_session_token"));
	return { Authorization: `Bearer ${token}` };
}

async function post(request: APIRequestContext, path: string, headers: object, data: object) {
	const answer = await request.post(`${API}${path}`, { headers: { ...headers }, data });
	expect(answer.ok(), await answer.text()).toBe(true);
	return answer.json();
}

/** The view a tool names, given the tool's answer as a client gives it. */
async function draw(page: Page, bearer: object, tool: string, args: object = {}) {
	const rpc = async (method: string, params: object) =>
		(
			await post(
				page.request,
				"/api/mcp?tz=UTC",
				{
					...bearer,
					Accept: "application/json, text/event-stream",
					"MCP-Protocol-Version": "2025-11-25",
				},
				{ jsonrpc: "2.0", id: 1, method, params },
			)
		).result;
	const { tools } = await rpc("tools/list", {});
	const uri = tools.find((t: { name: string }) => t.name === tool)._meta.ui.resourceUri;
	const html: string = (await rpc("resources/read", { uri })).contents[0].text;
	const result = await rpc("tools/call", { name: tool, arguments: args });

	await page.goto("about:blank");
	await page.setContent(
		'<iframe title="view" sandbox="allow-scripts" style="border:0;width:320px"></iframe>',
	);
	await page.evaluate(
		({ html, result }) => {
			const frame = document.querySelector("iframe") as HTMLIFrameElement;
			const tell = (message: object) =>
				frame.contentWindow?.postMessage({ jsonrpc: "2.0", ...message }, "*");
			window.addEventListener("message", ({ data }) => {
				if (data.method === "ui/initialize")
					tell({ id: data.id, result: { hostContext: { theme: "light", locale: "en-GB" } } });
				if (data.method === "ui/notifications/initialized")
					tell({ method: "ui/notifications/tool-result", params: result });
				if (data.method === "ui/notifications/size-changed")
					frame.style.height = `${data.params.height}px`;
			});
			frame.srcdoc = html;
		},
		{
			html: html.replace(
				"<head>",
				`<head><meta http-equiv="Content-Security-Policy" content="${CSP}">`,
			),
			result,
		},
	);
	const view = page.frameLocator("iframe");
	await expect(view.getByRole("heading", { level: 1 })).toBeVisible();
	// As tall as what is in it, and no wider than it was given.
	await expect
		.poll(() => page.locator("iframe").evaluate((f) => f.clientHeight))
		.toBeGreaterThan(180);
	expect(
		await view.locator("html").evaluate((e) => [e.scrollWidth, e.scrollHeight - e.clientHeight]),
	).toEqual([320, 0]);
	return view;
}

test("an assistant's client draws the week, the day and a ledger", async ({ page }) => {
	const errors: string[] = [];
	page.on("pageerror", (error) => errors.push(error.message));
	page.on("console", (said) => said.type() === "error" && errors.push(said.text()));
	const me = await session(page);
	const { token } = await post(page.request, "/api/account/mcp-tokens", me, { name: "Views" });
	const bearer = { Authorization: `Bearer ${token}` };

	const name = `<b>Harbour</b> ${Date.now()}`;
	const monday = new Date();
	monday.setUTCDate(monday.getUTCDate() - ((monday.getUTCDay() + 6) % 7) - 28);
	const from = monday.toISOString().slice(0, 10);
	const job = await post(page.request, "/api/projects/", me, {
		name,
		kind: "day_job",
		contract: {
			terms: [{ effective_from: from, schedule_type: "full_time", full_time_hours: 40 }],
		},
	});
	const now = new Date();
	const midnight = new Date(now.toISOString().slice(0, 10));
	for (const [start, end] of [
		[`${from}T09:00:00Z`, `${from}T15:30:00Z`],
		[midnight.toISOString(), now.toISOString()],
	])
		await post(page.request, "/api/beats/", me, { project_id: job.id, start, end });

	try {
		const week = await draw(page, bearer, "get_week");
		// As it was written, and not as markup.
		await expect(week.getByRole("listitem").filter({ hasText: name })).toContainText("Balance");

		const today = await draw(page, bearer, "get_today");
		await expect(today.getByRole("img", { name: /today$/ })).toBeVisible();
		await expect(today.getByRole("listitem").filter({ hasText: name })).toContainText("00:00");

		const ledger = await draw(page, bearer, "get_ledger", { project_name: job.id, weeks: 5 });
		await expect(ledger.getByRole("heading", { name })).toBeVisible();
		await expect(ledger.getByText(/today, counted since/)).toContainText("owed");
		const weeks = ledger.getByRole("group", { name: /^Hours a week/ });
		await weeks.focus();
		for (let i = 0; i < 4; i++) await page.keyboard.press("ArrowLeft");
		await expect(ledger.locator(".read")).toContainText("6h 30m of 40h");
	} finally {
		await post(page.request, `/api/projects/${job.id}/archive`, me, {});
	}
	expect(errors).toEqual([]);
});
