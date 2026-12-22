import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig } from "vite";
import { APP_NAME } from "./src/brand.ts";
import { manifest, type Target } from "./src/manifest.ts";

const root = import.meta.dirname;
const { version } = JSON.parse(readFileSync(resolve(root, "package.json"), "utf8"));

// The mode is the browser: `vite build --mode firefox`.
export default defineConfig(({ mode }) => {
	const target: Target = mode === "firefox" ? "firefox" : "chrome";
	const apiUrl = process.env.LIFEPETE_API_URL ?? "https://api.lifepete.com";
	const webUrl = process.env.LIFEPETE_WEB_URL ?? "https://lifepete.com";
	const granted = process.env.LIFEPETE_API_GRANTED === "true";

	return {
		define: {
			__API_URL__: JSON.stringify(apiUrl),
			__WEB_URL__: JSON.stringify(webUrl),
			__TARGET__: JSON.stringify(target),
			"process.env.NODE_ENV": JSON.stringify("production"),
		},
		build: {
			outDir: process.env.LIFEPETE_OUT_DIR ?? `dist/${target}`,
			emptyOutDir: true,
			target: "es2023",
			// The preload helper fetches with `document`, which a worker lacks.
			modulePreload: false,
			// React's licence and the fonts' go wherever they go.
			license: { fileName: "licenses.md" },
			rollupOptions: {
				input: {
					popup: resolve(root, "popup.html"),
					options: resolve(root, "options.html"),
					background: resolve(root, "src/background.ts"),
				},
				output: {
					// The manifest names background.js, so entries carry no hash.
					entryFileNames: "[name].js",
					chunkFileNames: "chunks/[name].js",
					assetFileNames: "assets/[name][extname]",
				},
			},
		},
		plugins: [
			{
				name: "manifest",
				generateBundle() {
					this.emitFile({
						type: "asset",
						fileName: "manifest.json",
						source: `${JSON.stringify(manifest({ target, version, apiUrl, granted }), null, 2)}\n`,
					});
				},
			},
			{
				name: "font-licenses",
				generateBundle() {
					for (const font of ["m-plus-rounded-1c", "zen-maru-gothic"]) {
						this.emitFile({
							type: "asset",
							fileName: `assets/${font}-OFL.txt`,
							source: readFileSync(resolve(root, `node_modules/@fontsource/${font}/LICENSE`)),
						});
					}
				},
			},
			{
				name: "app-name",
				transformIndexHtml: {
					order: "pre",
					handler: (html) => html.replaceAll("%APP_NAME%", APP_NAME),
				},
			},
		],
	};
});
