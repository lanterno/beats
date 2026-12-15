/**
 * Assistant Access Feature
 *
 * What the person lets an assistant outside the app read and do (docs/mcp.md):
 * asked in the same words and with the same choices whether it is given a token
 * in Settings or signs in on the page it sends them to. And the assistants
 * connected, with the notice of one this browser has not told the person of.
 */

export { AccessChoices } from "./AccessChoices";
export { ASSISTANTS_PATH, assistantsQuery } from "./assistants";
export { NewAssistantNotice } from "./NewAssistantNotice";
export { rememberOwnAssistant } from "./told";
export type { Access, AccessChoice, Change } from "./useAccessChoices";
export { useAccessChoices } from "./useAccessChoices";
export { WHAT_IT_READS, WHERE_IT_GOES } from "./words";
