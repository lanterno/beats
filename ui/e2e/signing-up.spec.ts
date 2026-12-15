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
