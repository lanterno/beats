import { expect, test } from "@playwright/test";

/**
 * The marketing page's pricing section (docs/pricing.md): the decided price
 * shown struck through while the beta's 100% discount applies. A buyer reads it
 * signed out, since `/` sends a session on to the app, but not a link to a section.
 */
test("a link to the price is read signed in too", async ({ page }) => {
	await page.goto("/#pricing");
	await expect(page.getByRole("region", { name: "Pricing" })).toBeInViewport();
	await page.goto("/insights");
	await page.goto("/");
	await expect(page).toHaveURL(/\/app$/);
});

test.describe("Pricing on the marketing page", () => {
	test.use({ storageState: { cookies: [], origins: [] } });

	test("the beta shows the real price, struck", async ({ page }) => {
		await page.goto("/");
		const pricing = page.getByRole("region", { name: "Pricing" });
		await expect(pricing).toBeVisible();
		// The struck €8 and the discount sit together: the price is known
		// before it is ever charged.
		await expect(pricing.locator("s", { hasText: "€8" })).toBeVisible();
		await expect(pricing.getByText("Free during beta")).toBeVisible();
		// Who pays it: nobody up to five, and from the sixth everybody.
		await expect(pricing.getByText("Free for up to five people")).toContainText(
			"for each person, the first five too",
		);
		await expect(pricing.getByText("Everybody who has joined counts")).toBeVisible();
	});
});
