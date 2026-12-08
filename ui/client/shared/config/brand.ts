/**
 * The product's name, as people see it: page title, PWA manifest, wordmarks.
 * `index.html` reaches it through the `%APP_NAME%` placeholder that
 * `vite.config.ts` fills in.
 *
 * Stamped from `shared/brand.json` by `scripts/gen_brand.py`, which also
 * writes it into the companion — edit the JSON and rerun the script, not
 * this line.
 */
export const APP_NAME = "LifePete";

/**
 * The AI assistant's name, as people see it: the nav label, the brief, the chat.
 * Code and routes still say coach (`/coach`, `entities/coach`); only what a
 * person reads says this. Stamped from the same `shared/brand.json`.
 */
export const ASSISTANT_NAME = "Pete";

/**
 * Where a person writes to reach the operator — the address PRIVACY.md gives
 * for deletion. Shown beside refusals the API words around it (a suspended
 * account's notice). Stamped from the same `shared/brand.json`.
 */
export const CONTACT_EMAIL = "ahmed.elghareeb@proton.me";
