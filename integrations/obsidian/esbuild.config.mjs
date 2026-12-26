import esbuild from "esbuild";
import process from "node:process";

const release = process.argv[2] === "production";
const context = await esbuild.context({
	banner: { js: "/* Built by esbuild. The source is in this plugin's repository. */" },
	entryPoints: ["src/main.ts"],
	bundle: true,
	external: ["obsidian"],
	format: "cjs",
	target: "es2022",
	logLevel: "info",
	sourcemap: release ? false : "inline",
	minifySyntax: release,
	outfile: "main.js",
});

if (release) {
	await context.rebuild();
	await context.dispose();
} else {
	await context.watch();
}
