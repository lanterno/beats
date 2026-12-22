/**
 * The two addresses of the account this build can connect to. Set at build
 * time (`vite.config.ts`), because the API's address is also what the manifest
 * lets the extension ask for: a build for another server is another manifest.
 */

import { originPattern } from "./manifest.ts";

/** The API's origin, with no slash at the end. */
export const API_URL: string = __API_URL__;

/** The web app's origin, where an account and a pairing code are made. */
export const WEB_URL: string = __WEB_URL__;

/** The browser this build is for. */
export const TARGET: "chrome" | "firefox" = __TARGET__;

/** What the extension asks the browser for before it can reach the API. */
export const API_ORIGINS: string[] = [originPattern(API_URL)];
