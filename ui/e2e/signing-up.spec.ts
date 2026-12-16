import { expect, test } from "@playwright/test";

/**
 * The passkey ceremony for real, with Chromium's virtual authenticator in place
 * of a finger: signed out, through the landing page, and on.
 */
test.use({ storageState: { cookies: [], origins: [] } });

test.beforeEach(async ({ page }) => {
	const cdp = await page.context().newCDPSession(page);
	await cdp.send("WebAuthn.enable");
	await cdp.send("WebAuthn.addVirtualAuthenticator", {
		options: {
			protocol: "ctap2",
			transport: "internal",
			hasResidentKey: true,
			hasUserVerification: true,
			isUserVerified: true,
			automaticPresenceSimulation: true,
		},
	});
});

test("signing up or in from an invitation goes on to the invitation", async ({ page }) => {
	test.skip(!!process.env.MAIL_CATCHER, "the code comes first: the next test's");
	const invitation = "/organisations/join/e2e-no-such-invitation";
	await page.goto(invitation);
	await expect(page).toHaveURL("/");

	await page
		.getByRole("button", { name: /sign in/i })
		.first()
		.click();
	await page.getByRole("button", { name: "Create an account" }).click();
	await page.getByLabel("Email").fill(`e2e-${Date.now()}@example.com`);
	await page.getByRole("button", { name: "Continue", exact: true }).click();
	await page.getByRole("button", { name: "Set Up Passkey" }).click();
	await expect(page).toHaveURL(invitation);
	// It stays: a second navigation used to follow and win.
	await page.waitForTimeout(1000);
	await expect(page).toHaveURL(invitation);

	await page.evaluate(() => localStorage.clear());
	await page.goto(invitation);
	await expect(page).toHaveURL("/");
	await page
		.getByRole("button", { name: /sign in/i })
		.first()
		.click();
	await page.getByRole("button", { name: "Sign In with Passkey", exact: true }).click();
	await expect(page).toHaveURL(invitation);
	await page.waitForTimeout(1000);
	await expect(page).toHaveURL(invitation);
});

/**
 * Where the API sends mail, a code comes between the address and the passkey.
 * With the catcher's web address in MAIL_CATCHER, and the API sending to it
 * (docs/account-controls.md § Addresses).
 */
test("signing up confirms the address, over a reload", async ({ page, request }) => {
	const catcher = process.env.MAIL_CATCHER;
	test.skip(!catcher, "the API sends no mail");
	const address = `e2e-${Date.now()}@example.com`;
	const code = async (mails: number) => {
		const search = `${catcher}/api/v1/search?query=to:${address}`;
		await expect
			.poll(async () => (await (await request.get(search)).json()).messages_count)
			.toBe(mails);
		const newest = (await (await request.get(search)).json()).messages[0].ID;
		const { Text } = await (await request.get(`${catcher}/api/v1/message/${newest}`)).json();
		return /\d{4} \d{4}/.exec(Text)?.[0] ?? "";
	};

	await page.goto("/");
	await page
		.getByRole("button", { name: /sign in/i })
		.first()
		.click();
	await page.getByRole("button", { name: "Create an account" }).click();
	await page.getByLabel("Email").fill(address);
	await page.getByRole("button", { name: "Continue", exact: true }).click();
	await page.getByLabel("Code", { exact: true }).fill("no");
	await page.getByRole("button", { name: "Confirm" }).click();
	await expect(page.getByRole("alert")).toContainText("4 tries");

	const typed = await code(1);
	await page.reload();
	await page.getByLabel("Code", { exact: true }).fill(typed);
	await page.getByRole("button", { name: "Confirm" }).click();
	await expect(page.getByRole("button", { name: "Set Up Passkey" })).toBeVisible();
	await page.reload();
	await page.getByRole("button", { name: "Set Up Passkey" }).click();
	await expect(page.getByRole("button", { name: "Set Up Passkey" })).toBeHidden();
	await expect.poll(() => page.evaluate(() => sessionStorage.getItem("beats.sign-up"))).toBeNull();
	await expect(page.getByRole("link", { name: "Settings" }).first()).toBeVisible();
});
