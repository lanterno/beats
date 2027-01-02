import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import { withPolicy } from "./content-policy";

const page = (scripts: string) => `<head>\n    <meta charset="UTF-8" />${scripts}</head>`;
const hash = (script: string) => `'sha256-${createHash("sha256").update(script).digest("base64")}'`;
const directive = (html: string, name: string) =>
	html
		.match(/content="([^"]+)"/)?.[1]
		.split("; ")
		.find((d) => d.startsWith(`${name} `));

describe("withPolicy", () => {
	it("lets a script written into the page run, by its hash, and no other", () => {
		const html = withPolicy(
			page(`<script>a("$&")</script><script type="application/ld+json">{}</script>`),
			{},
		);
		expect(directive(html, "script-src")).toBe(`script-src 'self' ${hash('a("$&")')}`);
	});

	it("is worked out again for a page that gained a script", () => {
		const first = withPolicy(page("<script>a()</script>"), {});
		const again = withPolicy(first.replace("</head>", "<script>b()</script></head>"), {});
		expect(again.match(/Content-Security-Policy/g)).toHaveLength(1);
		expect(directive(again, "script-src")).toContain(hash("b()"));
	});

	it("names the API of a split deployment, and nobody on one origin", () => {
		const split = withPolicy(page(""), { VITE_API_URL: "https://api.example.com/" });
		expect(directive(split, "connect-src")).toBe("connect-src 'self' https://api.example.com");
		const own = withPolicy(page(""), { VITE_API_URL: "" });
		expect(directive(own, "connect-src")).toBe("connect-src 'self'");
	});
});
