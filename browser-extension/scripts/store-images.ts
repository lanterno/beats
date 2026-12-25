/**
 * The pictures for the stores, taken from the built extension with a made-up
 * week in it: `pnpm store-images`, after `pnpm build`. Both stores take them at
 * these sizes (store/listing.md).
 */
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { launch } from "../e2e/launch.ts";
import { APP_NAME } from "../src/brand.ts";
import type { Stored } from "../src/messages.ts";
import { sample } from "./sample.ts";

const root = resolve(import.meta.dirname, "..");
const font = await readFile(
	`${root}/dist/chrome/assets/m-plus-rounded-1c-latin-700-normal.woff2`,
	"base64",
);
const mark = await readFile(`${root}/../shared/brand/mark.svg`, "utf8");

/** The time on every clock in the pictures: a Friday, with a week behind it. */
const now = new Date(2026, 9, 16, 12, 40);

const SKY = {
	light: { from: "#7fb4d8", to: "#d6e5d4", ink: "#27363f" },
	dark: { from: "#1a2446", to: "#6a5a82", ink: "#eff3f7" },
};

async function takeAll(scheme: "light" | "dark") {
	const extension = await launch("dist/chrome", { colorScheme: scheme, deviceScaleFactor: 2 });
	const { context, background } = extension;
	const page = await context.newPage();
	await page.clock.setFixedTime(now);
	await page.goto(extension.page("popup"));
	const keep = (stored: Stored) =>
		background.evaluate(
			([time, change]) => {
				// The background has a clock of its own.
				Date.now = () => time as number;
				return chrome.storage.local.set(change as object);
			},
			[now.getTime(), stored] as const,
		);
	const { local } = sample(now.getTime());
	if (!local) throw new Error("The sample is empty.");
	await keep({ local });

	const shot = async (name: "popup" | "options", width: number, height: number) => {
		await page.setViewportSize({ width, height });
		await page.goto(extension.page(name));
		await page.locator("main .panel").first().waitFor();
		await page.evaluate(() => document.fonts.ready);
		await page.waitForTimeout(300);
		return (await page.screenshot({ fullPage: name === "popup" })).toString("base64");
	};
	const popup = await shot("popup", 760, 300);
	await keep({ local: { ...local, running: null } });
	const options = await shot("options", 640, 700);
	await extension.close();
	return { popup, options };
}

interface Picture {
	file: string;
	size: [number, number];
	scheme: "light" | "dark";
	title: string;
	text?: string;
	/** The screenshot, how wide it is drawn, and whether it stands under the words. */
	image?: [string, number, "beside" | "under"];
}

const light = await takeAll("light");
const dark = await takeAll("dark");

const pictures: Picture[] = [
	{
		file: "1-timer.png",
		size: [1280, 800],
		scheme: "light",
		title: "One click, and the time counts",
		text: "Name what you are working on and press Start. No account, nothing to set up.",
		image: [light.popup, 960, "under"],
	},
	{
		file: "2-week.png",
		size: [1280, 800],
		scheme: "dark",
		title: "This week beside the last",
		text: "The hours of each project, and every day a click away. Left the timer on? End it earlier.",
		image: [dark.popup, 960, "under"],
	},
	{
		file: "3-yours.png",
		size: [1280, 800],
		scheme: "light",
		title: "Your time stays in your browser",
		text: "Take it away as a CSV. Or connect a free account when you want it on your other devices.",
		image: [light.options, 640, "beside"],
	},
	{ file: "promo-440x280.png", size: [440, 280], scheme: "light", title: APP_NAME },
];

const { context, close } = await launch("dist/chrome", { deviceScaleFactor: 1 });
const page = await context.newPage();
for (const { file, size, scheme, title, text, image } of pictures) {
	const [width, height] = size;
	const sky = SKY[scheme];
	await page.setViewportSize({ width, height });
	await page.setContent(`<!doctype html><style>
		@font-face { font-family: Rounded; src: url(data:font/woff2;base64,${font}); }
		body { margin: 0; width: ${width}px; height: ${height}px; overflow: hidden; display: flex;
			font-family: Rounded; color: ${sky.ink}; background: linear-gradient(${sky.from}, ${sky.to}); }
		.words { flex: 1; align-self: center; padding: 0 56px 0 84px; }
		.words svg { width: 64px; height: 64px; }
		h1 { font-size: 52px; line-height: 1.15; margin: 26px 0 18px; }
		p { font-size: 23px; line-height: 1.5; margin: 0; }
		img { align-self: flex-start; margin: 44px 84px 0 0; border-radius: 20px;
			box-shadow: 0 34px 70px -24px rgb(10 25 45 / .55); }
		.under { flex-direction: column; align-items: center; }
		.under .words { flex: none; padding: 40px 0 0; text-align: center; }
		.under .words svg { display: none; }
		.under h1 { margin: 0 0 10px; }
		.under img { align-self: center; margin: 34px 0 0; }
		.small { flex: 1; display: grid; place-content: center; justify-items: center; }
		.small svg { width: 104px; height: 104px; }
		.small h1 { font-size: 46px; margin: 12px 0 0; }
	</style>
	<body class="${image?.[2] ?? ""}">
	<div class="${image ? "words" : "small"}">${mark}<h1>${title}</h1>${text ? `<p>${text}</p>` : ""}</div>
	${image ? `<img width="${image[1]}" src="data:image/png;base64,${image[0]}">` : ""}`);
	await page.evaluate(() => document.fonts.ready);
	await page.waitForTimeout(200);
	await page.screenshot({ path: `${root}/store/${file}` });
}
await close();
