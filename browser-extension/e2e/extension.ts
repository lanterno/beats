import { type BrowserContext, test as base, type Page } from "@playwright/test";
import { launch } from "./launch.ts";

interface Extension {
	context: BrowserContext;
	/** Open one of its pages in a tab, the popup at the popup's size. */
	open(page: "popup" | "options"): Promise<Page>;
	/** What the toolbar's badge says. */
	badge(): Promise<string>;
}

/** `build` is the folder that holds the extension under test. */
export const test = base.extend<{ build: string; extension: Extension }>({
	build: ["dist/chrome", { option: true }],
	extension: async ({ build }, use) => {
		const { context, background, page: address, close } = await launch(build);
		await use({
			context,
			async open(name) {
				const page = await context.newPage();
				if (name === "options") await page.setViewportSize({ width: 900, height: 800 });
				await page.goto(address(name));
				return page;
			},
			badge: () => background.evaluate(() => chrome.action.getBadgeText({})),
		});
		await close();
	},
});

export { expect } from "@playwright/test";
