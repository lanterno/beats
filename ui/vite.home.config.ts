import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react-swc";
import { defineConfig } from "vite";

const here = path.dirname(fileURLToPath(import.meta.url));

/**
 * The app once more, to run in Node and write the HTML of the home page and of the pages
 * beside it (scripts/prerender-home.mjs). Under the same variables as `pnpm build`, whose
 * pictures and links it names. Of what it writes, only the pictures `pnpm build` has not are
 * served: those of the pages beside the home page.
 */
export default defineConfig({
	publicDir: false,
	plugins: [react()],
	build: { ssr: "client/app/prerender.tsx", outDir: "dist/home", ssrEmitAssets: true },
	resolve: { alias: { "@": path.resolve(here, "client") } },
});
