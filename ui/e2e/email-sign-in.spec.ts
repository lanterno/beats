import { expect, test } from "@playwright/test";
import { CATCHER, codeIn, newest } from "./mail";

/**
 * Signing in with a code that really goes through the mail, by somebody who has no
 * passkey and never makes one (docs/account-controls.md § Signing in by email). Run
 * where the API has the door open (`EMAIL_SIGN_IN=true`).
 */
test.use({ storageState: { cookies: [], origins: [] } });

test("an address makes an account, over a reload, and opens it again", async ({
	page,
	request,
}) => {
	test.skip(!CATCHER, "the API sends no mail");
	const address = `e2e-${Date.now()}@example.com`;
	await page.goto("/sign-in");
	const ask = page.getByRole("button", { name: "Email me a code" });
	const door = await page.request.get("http://localhost:7999/api/auth/email");
	test.skip(!door.ok() || !(await door.json()).offered, "nobody is signed in by email");

	await page.getByLabel("Email").fill(address);
	await ask.click();
	await expect(page.getByLabel("Code", { exact: true })).toBeVisible();
	const first = codeIn(await newest(request, address, 1));
	await page.reload();
	await page.getByLabel("Code", { exact: true }).fill(first);
	await page.getByRole("button", { name: "Confirm" }).click();
	await page.getByRole("button", { name: "Create an account" }).click();
	await page.getByRole("button", { name: "Not now" }).click();
	await expect(page).toHaveURL("/app");
	await expect(page.getByRole("complementary").getByText(address)).toBeVisible();
	// What they just made is no news to them.
	await expect(page.getByRole("region", { name: /on your account/ })).toBeHidden();

	await page.evaluate(() => localStorage.clear());
	await page.goto("/settings?tab=security");
	await expect(page).toHaveURL("/sign-in");
	await page.getByLabel("Email").fill(address.toUpperCase());
	await ask.click();
	// The second told the address that it opens an account.
	const again = codeIn(await newest(request, address, 3));
	await page.getByLabel("Code", { exact: true }).fill(again);
	await page.getByRole("button", { name: "Confirm" }).click();
	await expect(page).toHaveURL("/settings?tab=security");
	const row = page.getByRole("main").getByRole("listitem").filter({ hasText: address });
	await expect(row.getByText("Your only way in")).toBeVisible();
});
