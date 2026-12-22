/**
 * What the stores are given, in packages/: a zip for each, and the source that
 * Mozilla's reviewers rebuild the Firefox one from. Run as `pnpm package`,
 * which builds first.
 */
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");
const run = (command: string, args: string[], cwd = root) =>
	execFileSync(command, args, { cwd, encoding: "utf8" });

const strays = Object.keys(process.env).filter((name) => name.startsWith("LIFEPETE_"));
if (strays.length > 0) {
	throw new Error(`${strays.join(", ")} would build it for another server: unset it first.`);
}

const { version } = JSON.parse(readFileSync(`${root}/package.json`, "utf8")) as { version: string };
rmSync(`${root}/packages`, { recursive: true, force: true });
mkdirSync(`${root}/packages`);

for (const target of ["chrome", "firefox"]) {
	const zip = `${root}/packages/${target}-${version}.zip`;
	run("zip", ["-q", "-X", "-r", zip, "."], `${root}/dist/${target}`);
	console.log(zip);
}

// From the commit, so what was built has to be what is committed.
if (run("git", ["status", "--porcelain", "--", "."]) === "") {
	const zip = `${root}/packages/source-${version}.zip`;
	run("git", ["archive", "--format=zip", `--output=${zip}`, "HEAD"]);
	console.log(zip);
} else {
	console.warn("No source zip: commit what is here first, then run this again.");
}
