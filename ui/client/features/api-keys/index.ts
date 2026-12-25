/**
 * API Keys Feature
 *
 * The keys a person makes for scripts of their own (docs/public-api.md): the one
 * read the Settings list and the notice of a new one (`widgets/new-access`)
 * share, and making and revoking one.
 */
export { apiKeysQuery, makeApiKey, revokeApiKey } from "./keys";
