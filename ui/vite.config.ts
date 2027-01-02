import { copyFileSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react-swc";
import { defineConfig, loadEnv } from "vite";
import { VitePWA } from "vite-plugin-pwa";
// Imported by path, not through the `@/shared/config` barrel: the barrel reads
// `import.meta.env`, which does not exist while Vite loads this file.
import { APP_NAME } from "./client/shared/config/brand";
import { withPolicy } from "./scripts/content-policy";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => ({
	server: {
		host: "::",
		port: 8080,
		fs: {
			allow: ["./client", "./"],
			deny: [".env", ".env.*", "*.{crt,pem}", "**/.git/**"],
		},
	},
	build: {
		outDir: "dist/spa",
	},
	plugins: [
		react(),
		// index.html cannot import the name, so it carries `%APP_NAME%` and this
		// fills it in, before Vite's own `%ENV%` pass sees the placeholder.
		{
			name: "app-name",
			transformIndexHtml: {
				order: "pre",
				handler: (html: string) => html.split("%APP_NAME%").join(APP_NAME),
			},
		},
		// What the browser may run and reach, last, when the page's scripts are all in it.
		{
			name: "content-policy",
			apply: "build",
			transformIndexHtml: {
				order: "post",
				handler: (html: string) => withPolicy(html, loadEnv(mode, __dirname)),
			},
		},
		// /version.json: the commit this bundle was built from, so the back
		// office can say which web release is live (docs/backoffice.md § The
		// pages, Releases). Written only when VITE_GIT_SHA is set (CI); a local
		// build ships none, which the back office reads as "unknown".
		{
			name: "version-json",
			generateBundle() {
				const sha = process.env.VITE_GIT_SHA;
				if (!sha) return;
				this.emitFile({
					type: "asset",
					fileName: "version.json",
					source: `${JSON.stringify({ sha })}\n`,
				});
			},
		},
		// The typefaces are given away under a licence that travels with every copy.
		{
			name: "font-licenses",
			generateBundle() {
				for (const font of ["m-plus-rounded-1c", "zen-maru-gothic"]) {
					this.emitFile({
						type: "asset",
						fileName: `assets/${font}-OFL.txt`,
						source: readFileSync(
							path.resolve(__dirname, `node_modules/@fontsource/${font}/LICENSE`),
						),
					});
				}
			},
		},
		// The page every address of the app starts from, under a name of its own: on
		// lifepete.com `index.html` becomes the home page after the build
		// (scripts/prerender-home.mjs). Before the worker's list is made, which has this one.
		{
			name: "app-html",
			apply: "build",
			writeBundle({ dir }: { dir?: string }) {
				if (dir) copyFileSync(path.join(dir, "index.html"), path.join(dir, "app.html"));
			},
		},
		VitePWA({
			registerType: "autoUpdate",
			// The app registers the worker itself (client/app/release.ts), so that
			// an open page also moves onto a new release; the plugin's script would
			// only register it.
			injectRegister: false,
			includeAssets: [
				"favicon.svg",
				"favicon.ico",
				"apple-touch-icon.png",
				"pwa-192.svg",
				"pwa-512.svg",
				"pwa-maskable-512.svg",
			],
			manifest: {
				name: `${APP_NAME} — Time Tracker`,
				short_name: APP_NAME,
				description: "Personal time tracking with insights, streaks, and a wall clock",
				theme_color: "#8CC1E2",
				background_color: "#E4F0F1",
				display: "standalone",
				start_url: "/",
				icons: [
					{
						src: "pwa-192.svg",
						sizes: "192x192",
						type: "image/svg+xml",
						purpose: "any",
					},
					{
						src: "pwa-512.svg",
						sizes: "512x512",
						type: "image/svg+xml",
						purpose: "any",
					},
					{
						// Full-bleed: a launcher that cuts its own shape would
						// otherwise show the tile's corners inside its own.
						src: "pwa-maskable-512.svg",
						sizes: "512x512",
						type: "image/svg+xml",
						purpose: "maskable",
					},
				],
			},
			workbox: {
				// A new worker takes over every open page at once. The plugin sets
				// both only when it registers the worker itself, and with
				// `injectRegister: false` a new worker would wait for every tab to close.
				skipWaiting: true,
				clientsClaim: true,
				globPatterns: ["**/*.{js,css,html,svg,png,ico,woff2}"],
				// The privacy policy is asked for each time: a copy kept on the device would
				// be last release's. So is every page beside the app, which is an address that
				// ends in .html or .xml (scripts/gen_pages.py writes the others after the
				// build), and all under /docs, which leads to one and has a download: without the second
				// pattern the app would open instead, also for a link with a `?utm_source=` on it.
				// Nor the letters most people's pages never have.
				// And index.html, which on lifepete.com is the home page: offline, and on every
				// address, the worker answers with app.html.
				navigateFallback: "/app.html",
				globIgnores: [
					"index.html",
					"privacy.html",
					"assets/*-{latin-ext,vietnamese,greek,cyrillic,94,107}-*.woff2",
				],
				navigateFallbackDenylist: [/^[^?]*\.(html|xml)(\?|$)/, /^\/docs(\/|\?|$)/],
				// Deletes the `api-cache` an older worker left on the device (see below).
				importScripts: ["sw-retired-caches.js"],
				// No rule here matches the API, on purpose, so the worker never sees an
				// /api/ request and every read goes to the network. A Cache Storage
				// entry is keyed by URL alone: it ignores the Authorization header and
				// outlives sign-out, so a cached read could answer whoever uses the
				// device next. It ignores Cache-Control too, so it would also keep the
				// public report (`/api/reports/`), which the API sends `no-store` so a
				// shared machine keeps no copy of a client's hours. Nothing offline
				// reads it either: the timer keeps its own state and queued writes wait
				// in IndexedDB (`shared/lib/mutationQueue.ts`).
				runtimeCaching: [
					{
						// The typefaces' files left out of the list above: kept once fetched, so
						// a name in Greek is drawn the same offline. A file is renamed when it changes.
						urlPattern: ({ sameOrigin, url }) =>
							sameOrigin && /^\/assets\/.*\.woff2$/.test(url.pathname),
						handler: "CacheFirst",
						options: { cacheName: "typefaces", expiration: { maxEntries: 30 } },
					},
				],
			},
		}),
	],
	resolve: {
		alias: {
			"@": path.resolve(__dirname, "./client"),
		},
	},
}));
