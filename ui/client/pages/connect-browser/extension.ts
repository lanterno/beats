import { config } from "@/shared/config";

/**
 * Where a code for the browser extension may go: the addresses its own window
 * asks to come back to, which the browser hands to that extension and to nothing
 * else (docs/browser-extension.md, decision 4). Each is made of the extension's
 * id in one store. Any other extension could open this page too and name its
 * own, so an address missing here is refused; the person can still type a code.
 */
const ADDRESSES = [
	// Firefox: the SHA-1 of the id in the manifest, `timer@lifepete.com`.
	"https://7a713a4c6b484734ea63f7f9fa671dd69a6082d1.extensions.allizom.org/",
	// Chrome: the id its store gave the first upload.
	"https://pbhpjmjpeigafngofialnidghmpjfkki.chromiumapp.org/",
	// Edge: `https://<id>.chromiumapp.org/` too, once its store has given an id.
];

/** An unpacked extension's id comes from its folder. */
const UNPACKED = /^https:\/\/[a-p]{32}\.chromiumapp\.org\/$/;

export function isTheExtension(address: string): boolean {
	return ADDRESSES.includes(address) || (config.isDev && UNPACKED.test(address));
}
