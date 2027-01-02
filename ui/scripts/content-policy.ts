/**
 * What the browser may run and reach on a page of the app, written into the page itself as it
 * is built: lifepete.com's host and the nginx of somebody's own copy then hold it alike, and
 * the hash of each script written into the page is worked out from the page, so that an edit
 * to one cannot stop it from running. The session's token is in localStorage, which any
 * script on the page can read, so a script that got onto one would have the account.
 *
 * `frame-ancestors` is not here: a browser takes that from a header alone (firebase.json,
 * nginx.conf). Nor is the dev server's page, whose scripts Vite writes as it goes.
 *
 * Under the variables of the build, which say where the API, the status file and the visitor
 * counter are (client/shared/config, client/shared/lib/landingAnalytics.ts). A page that
 * starts to ask another host needs it here, and in PRIVACY.md first.
 */
import { createHash } from "node:crypto";

const META = /\s*<meta http-equiv="Content-Security-Policy"[^>]*>/g;
const CHARSET = '<meta charset="UTF-8" />';

const origin = (url?: string) => (url?.trim() ? [new URL(url.trim()).origin] : []);

/** `html` with the policy for the scripts it has now, in place of one it had. */
export function withPolicy(
	html: string,
	env: Record<string, string | undefined> = process.env,
): string {
	const bare = html.replace(META, "");
	if (bare.split(CHARSET).length !== 2) throw new Error(`the page needs one ${CHARSET}`);
	// A script of data, such as the one search engines read, is never run and needs no hash.
	const written = [...bare.matchAll(/<script>([\s\S]*?)<\/script[^>]*>/gi)].map(
		([, script]) => `'sha256-${createHash("sha256").update(script).digest("base64")}'`,
	);
	const counted = Boolean(env.VITE_CF_WEB_ANALYTICS_TOKEN);
	const policy = [
		"default-src 'self'",
		[
			"script-src 'self'",
			...written,
			...(counted ? ["https://static.cloudflareinsights.com"] : []),
		],
		// The dialogs and the toasts write styles of their own as they open.
		"style-src 'self' 'unsafe-inline'",
		"font-src 'self' data:",
		// An organisation's logo is at whatever address it gave.
		"img-src * data:",
		[
			"connect-src 'self'",
			...origin(env.VITE_API_URL),
			...origin(env.VITE_STATUS_URL),
			...(counted ? ["https://cloudflareinsights.com"] : []),
		],
		"object-src 'none'",
		"base-uri 'none'",
		"form-action 'self'",
	]
		.map((directive) => [directive].flat().join(" "))
		.join("; ");
	// Right behind the charset: it holds only for what comes after it.
	return bare.replace(
		CHARSET,
		() => `${CHARSET}\n    <meta http-equiv="Content-Security-Policy" content="${policy}" />`,
	);
}
