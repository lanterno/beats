import { expect, test } from "@playwright/test";
import { CATCHER } from "./mail";

/**
 * A stranger's first minute: a new account, one name, one press, and the clock runs, with
 * nothing on the page that judges a week nobody has worked yet.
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
	test.skip(!!CATCHER, "a code comes first: signing-up.spec.ts has that way");
	// An address of its own, as another person has: five sign-ups a minute come from one.
	const address = `10.${[16, 8, 0].map((bits) => (Date.now() >> bits) & 255).join(".")}`;
	await page.route("**/api/auth/**", (route) =>
		route.continue({ headers: { ...route.request().headers(), "x-forwarded-for": address } }),
	);
	await page.goto("/sign-in");
	await page.getByRole("button", { name: "Create an account" }).click();
	await page.getByLabel("Email").fill(`e2e-first-${Date.now()}@example.com`);
	await page.getByRole("button", { name: "Continue", exact: true }).click();
	await page.getByRole("button", { name: "Set up a passkey" }).click();
	await expect(page.getByLabel("What are you working on?")).toBeVisible();
});

for (const width of [360, 1440]) {
	test.describe(`at ${width} px`, () => {
		test.use({ viewport: { width, height: 844 } });

		test("a new account runs a timer after one name and one press", async ({ page }) => {
			const scored: string[] = [];
			page.on("request", (r) => r.url().includes("/intelligence/score") && scored.push(r.url()));
			await page.getByLabel("What are you working on?").fill("Garden shed");
			await page.getByRole("button", { name: "Start the clock" }).click();

			await expect(page.getByRole("button", { name: "Stop the timer on Garden shed" })).toHaveCount(
				// The sidebar's row and the page's; on a phone the sidebar is a drawer.
				width === 360 ? 1 : 2,
			);

			// Stopped, the project stays picked: Start goes on with it.
			const main = page.getByRole("main");
			await main.getByRole("button", { name: "Stop the timer on Garden shed" }).click();
			await expect(
				main.getByRole("button", { name: "Start the timer on Garden shed" }),
			).toBeVisible();
			await expect(main.getByRole("heading", { name: "Projects" })).toBeVisible();
			await page.waitForLoadState("networkidle");
			expect(scored).toEqual([]);

			// The narrowest phone in common use: the first screen, with the question under it,
			// must not slide sideways.
			expect(
				await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
			).toBeLessThanOrEqual(0);

			// Asked once a session is finished, and once only.
			await main.getByRole("button", { name: "A friend" }).click();
			await expect(main.getByText("Thank you, that helps.")).toBeVisible();
			await page.reload();
			await expect(main.getByRole("heading", { name: "Projects" })).toBeVisible();
			await expect(main.getByText(/Where did you hear of/)).toHaveCount(0);

			if (width === 360) await page.getByRole("button", { name: "Open menu" }).click();
			await expect(
				page.getByRole("button", { name: "Start", exact: true }).filter({ visible: true }),
			).toBeEnabled();
		});
	});
}

test("a day job starts with a balance that knows its canton, and switching is one press", async ({
	page,
}) => {
	await page.getByLabel("What are you working on?").fill("Acme");
	await page.getByText("Day job", { exact: true }).click();
	await page.getByLabel("Hours you owe a week").fill("42");
	await page.getByLabel("Public holidays of").selectOption("CH");
	await page.getByLabel("Canton, state or region").selectOption("TI");
	await page.getByRole("button", { name: "Start the clock" }).click();
	const main = page.getByRole("main");
	await expect(main.getByRole("button", { name: "Stop the timer on Acme" })).toBeVisible();

	await main.getByRole("button", { name: "Acme", exact: false }).first().click();
	await expect(page.getByText("Day job · 42 h/week · CH-TI")).toBeVisible();

	await page.getByRole("button", { name: "New project" }).first().click();
	await page.getByLabel("Name").fill("Side thing");
	await page.getByRole("button", { name: "Create project" }).click();
	// The page says so before the API does, and leaving it now would cancel the write.
	const switched = page.waitForResponse((r) => r.url().includes("/switch") && r.ok());
	await main.getByRole("button", { name: "Switch the timer to Side thing" }).click();
	await switched;
	await expect(main.getByRole("button", { name: "Stop the timer on Side thing" })).toBeVisible();
	await page.goto("/app");
	await expect(main.getByRole("button", { name: "Stop the timer on Side thing" })).toBeVisible();
	await expect(main.getByRole("button", { name: "Switch the timer to Acme" })).toBeVisible();
});
