import { type APIRequestContext, expect, test } from "@playwright/test";

/**
 * An address added to the account and made the main one, with codes that really go
 * through the mail: run where the API sends to a catcher (docs/account-controls.md
 * § Addresses).
 */
const catcher = process.env.MAIL_CATCHER;
test.skip(!catcher, "the API sends no mail");

async function newest(request: APIRequestContext, to: string, mails: number): Promise<string> {
	const search = `${catcher}/api/v1/search?query=to:${to}`;
	const read = async () => (await request.get(search)).json();
	await expect.poll(async () => (await read()).messages_count).toBe(mails);
	const { ID } = (await read()).messages[0];
	return (await (await request.get(`${catcher}/api/v1/message/${ID}`)).json()).Text;
}

test("an address is added with its code, made the main one and removed", async ({
	page,
	request,
}) => {
	const address = `e2e-${Date.now()}@example.com`;
	await page.goto("/settings?tab=security");
	await page.getByRole("button", { name: "Add an address" }).click();
	await page.getByLabel("Email address to add").fill(address);
	await page.getByRole("button", { name: "Send a code" }).click();
	await expect(page.getByLabel("Code", { exact: true })).toBeVisible();
	const code = /\d{4} \d{4}/.exec(await newest(request, address, 1))?.[0] ?? "";

	// Reading the mail may reload the page.
	await page.reload();
	await page.getByLabel("Code", { exact: true }).fill(code);
	await page.getByRole("button", { name: "Confirm", exact: true }).click();
	const row = page.getByRole("main").getByRole("listitem").filter({ hasText: address });
	await expect(row).toBeVisible();
	await expect(page.getByRole("region", { name: /new email address/i })).toBeHidden();

	await row.getByRole("button", { name: "Make it the main one" }).click();
	await expect(row.getByText("Main", { exact: true })).toBeVisible();
	await expect(page.getByRole("complementary").getByText(address)).toBeVisible();
	expect(await newest(request, address, 2)).toContain("main email address");

	// Put back as it was for the next run.
	const first = page
		.getByRole("main")
		.getByRole("listitem")
		.filter({ hasText: "e2e@example.test" });
	await first.getByRole("button", { name: "Make it the main one" }).click();
	await page.getByRole("button", { name: `Remove ${address}` }).click();
	await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
	await expect(row).toBeHidden();
	expect(await newest(request, address, 4)).toContain("no longer writes to it");
});
