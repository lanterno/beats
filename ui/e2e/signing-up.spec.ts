import { expect, test } from "@playwright/test";
import { CATCHER, codeIn, newest } from "./mail";

/**
 * The passkey ceremony for real, with Chromium's virtual authenticator in place
 * of a finger: signed out, through the sign-in page, and on.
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
	test.skip(!!CATCHER, "the code comes first: the next test's");
	const invitation = "/organisations/join#e2e-no-such-invitation";
	await page.goto(invitation);
	await expect(page).toHaveURL("/sign-in");

	// It opens on making an account, since most who follow one have none.
	await page.getByLabel("Email").fill(`e2e-${Date.now()}@example.com`);
	await page.getByRole("button", { name: "Continue", exact: true }).click();
	await page.getByRole("button", { name: "Set up a passkey" }).click();
	await expect(page).toHaveURL(invitation);
	// It stays: a second navigation used to follow and win.
	await page.waitForTimeout(1000);
	await expect(page).toHaveURL(invitation);

	await page.evaluate(() => localStorage.clear());
	// Only what is behind the # would differ, and that loads no page.
	await page.goto("about:blank");
	await page.goto(invitation);
	await expect(page).toHaveURL("/sign-in");
	await page.getByRole("button", { name: "Sign in", exact: true }).click();
	await page.getByRole("button", { name: "Continue with a passkey" }).click();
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
	test.skip(!CATCHER, "the API sends no mail");
	const address = `e2e-${Date.now()}@example.com`;

	await page.goto("/");
	await page.getByRole("link", { name: "Get started" }).first().click();
	await page.getByLabel("Email").fill(address);
	await page.getByRole("button", { name: "Continue", exact: true }).click();
	await page.getByLabel("Code", { exact: true }).fill("no");
	await page.getByRole("button", { name: "Confirm" }).click();
	await expect(page.getByRole("alert")).toContainText("4 tries");

	const typed = codeIn(await newest(request, address, 1));
	await page.reload();
	await page.getByLabel("Code", { exact: true }).fill(typed);
	await page.getByRole("button", { name: "Confirm" }).click();
	await expect(page.getByRole("button", { name: "Set up a passkey" })).toBeVisible();
	await page.reload();
	await page.getByRole("button", { name: "Set up a passkey" }).click();
	await expect(page.getByRole("button", { name: "Set up a passkey" })).toBeHidden();
	await expect.poll(() => page.evaluate(() => sessionStorage.getItem("beats.sign-up"))).toBeNull();
	await expect(page.getByRole("link", { name: "Settings" }).first()).toBeVisible();
});
