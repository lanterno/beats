import { existsSync, readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it } from "vitest";
import { config } from "@/shared/config";
import { BESIDE_PAGES } from "./besidePages";
import HomePage from "./HomePage";

const { docsUrl } = config;
afterEach(() => {
	config.docsUrl = docsUrl;
});

function markup(Page: () => React.ReactNode, docs: string) {
	config.docsUrl = docs;
	const page = document.createElement("div");
	page.innerHTML = renderToStaticMarkup(<Page />);
	return page;
}

const linksOf = (page: Element) =>
	[...page.querySelectorAll("a")].map((link) => link.getAttribute("href") ?? "");

/** The file a link of ours opens, as it lies in the repository; "" for a page of the app's. */
function fileOf(address: string): string {
	const github = address.match(/^https:\/\/github\.com\/lanterno\/beats\/blob\/main\/(.+)$/);
	if (github) return `../${github[1]}`;
	if (["/month.html", "/monat.html"].includes(address)) return `client/month${address}`;
	if (address === "/privacy.html") return `public${address}`;
	return address.endsWith(".html") ? `../site${address}` : "";
}

describe("the pages beside the home page", () => {
	const beside = BESIDE_PAGES.map((page) => page.address);

	it.each(BESIDE_PAGES)("every link on $address leads somewhere", ({ Page }) => {
		const page = markup(Page as () => React.ReactNode, "/docs");
		const home = markup(HomePage, "/docs");
		const lost = linksOf(page).filter((href) => {
			const [address, part] = href.split("#");
			if (address === "") return !page.querySelector(`[id="${part}"]`);
			if (address === "/") return part && !home.querySelector(`[id="${part}"]`);
			const file = fileOf(address);
			if (file === "" || beside.includes(address)) return false;
			if (!existsSync(file)) return true;
			return part && file.endsWith(".html") && !readFileSync(file, "utf8").includes(`id="${part}"`);
		});
		expect(lost).toEqual([]);
	});

	it("are linked from the home page of lifepete.com, and from no copy's", () => {
		const linked = (docs: string) =>
			beside.filter((address) => linksOf(markup(HomePage, docs)).includes(address));
		expect(linked("/docs")).toEqual(beside);
		expect(linked("")).toEqual([]);
	});
});
