import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react-swc";
import { defineConfig } from "vite";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "client/month");

/**
 * The month sheet, lifepete.com's one page beside the app with a script of its own: written
 * into the built site by the deploy job alone, like the pages of `scripts/gen_pages.py`, so
 * nobody's own copy carries it. `pnpm dev:month` shows it at /monat.html. With `--ssr` it
 * builds the page's words instead, for `scripts/prerender-month.mjs` to write into the two
 * built pages.
 */
export default defineConfig(({ isSsrBuild }) => ({
	root,
	// The favicon alone would come from it, and the site has that already.
	publicDir: false,
	plugins: [react()],
	build: isSsrBuild
		? {
				// The page's words, to run in Node (scripts/prerender-month.mjs). Nothing of it is served.
				outDir: path.resolve(here, "dist/month"),
				emptyOutDir: true,
				rollupOptions: { input: path.resolve(root, "unscripted.tsx") },
			}
		: {
				outDir: path.resolve(here, "dist/spa"),
				emptyOutDir: false,
				// Under /assets, which is served as never changing: every name has a hash in it.
				assetsDir: "assets/month",
				rollupOptions: {
					input: [path.resolve(root, "month.html"), path.resolve(root, "monat.html")],
				},
			},
}));
