import { APP_NAME } from "./brand.ts";

export type Target = "chrome" | "firefox";

export interface ManifestOptions {
	target: Target;
	version: string;
	/** The API's origin, which the extension may ask to reach. */
	apiUrl: string;
	/** The API's origin is granted at install, for a browser nobody can click in. */
	granted?: boolean;
}

/** An origin as the browsers' permissions write it: Firefox takes no port. */
export function originPattern(url: string): string {
	const { protocol, hostname } = new URL(url);
	return `${protocol}//${hostname}/*`;
}

/**
 * The manifest of one browser's build.
 *
 * Nothing in it warns at install: `storage`, `alarms` and `identity` are silent, and the
 * API's origin is optional, asked for on the options page by somebody who has
 * chosen to connect an account. Keep it that way — a permission added to the
 * required list is a warning shown to everybody who only wants the timer, and
 * one added in an update turns the extension off until it is accepted.
 */
export function manifest({ target, version, apiUrl, granted }: ManifestOptions) {
	const origins = [originPattern(apiUrl)];
	const icons = {
		16: "icons/icon-16.png",
		32: "icons/icon-32.png",
		48: "icons/icon-48.png",
		128: "icons/icon-128.png",
	};
	return {
		manifest_version: 3,
		// What it is before whose it is, which nobody in a store knows yet. Firefox
		// and Edge take 45 characters.
		name: `Time tracker for work hours: ${APP_NAME}`,
		short_name: APP_NAME,
		version,
		description: "A one-click timer for what you work on. No account needed.",
		homepage_url: "https://lifepete.com",
		icons,
		action: {
			default_popup: "popup.html",
			default_icon: { 16: icons[16], 32: icons[32] },
			default_title: APP_NAME,
		},
		options_ui: { page: "options.html", open_in_tab: true },
		// Firefox runs a background page and refuses the worker; Chrome the
		// reverse. One file serves both.
		background:
			target === "firefox"
				? { scripts: ["background.js"], type: "module" }
				: { service_worker: "background.js", type: "module" },
		// `identity` opens the web app to connect an account and takes its answer. It
		// can't be optional in Firefox.
		permissions: ["storage", "alarms", "identity"],
		...(granted ? { host_permissions: origins } : { optional_host_permissions: origins }),
		commands: {
			"toggle-timer": {
				// Not T: Chrome keeps Alt+Shift+T for its own toolbar and then gives no key at all.
				suggested_key: { default: "Alt+Shift+K" },
				description: "Start the last project, or stop the timer",
			},
		},
		...(target === "firefox"
			? {
					browser_specific_settings: {
						gecko: {
							id: "timer@lifepete.com",
							// The first with the built-in consent for data an add-on sends.
							strict_min_version: "140.0",
							// Nothing leaves the browser until an account is connected, and
							// then the browser asks for these (docs/browser-extension.md).
							data_collection_permissions: {
								required: ["none"],
								optional: ["authenticationInfo", "personallyIdentifyingInfo"],
							},
						},
					},
				}
			: { minimum_chrome_version: "121" }),
	};
}
