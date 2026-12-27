import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react-swc";
import { defineConfig } from "vite";

const here = path.dirname(fileURLToPath(import.meta.url));

/**
 * The app once more, to run in Node and write the home page's HTML
 * (scripts/prerender-home.mjs). Under the same variables as `pnpm build`, whose pictures
 * and links it names; nothing of it is served.
 */
export default defineConfig({
	publicDir: false,
	plugins: [react()],
	build: { ssr: "client/app/prerender.tsx", outDir: "dist/home" },
	resolve: { alias: { "@": path.resolve(here, "client") } },
});
