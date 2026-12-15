/**
 * The page's idioms, in the settings page's voice (`pages/settings/styles.ts`).
 * Pages do not import from one another, so they are repeated here.
 */

/** The page's title, as long as a sentence. */
export const TITLE =
	"font-heading text-[19px] leading-snug font-extrabold tracking-[-0.01em] text-foreground break-words";

/** `.lbl` — 10.5 px, bold, letter-spaced, muted. */
export const LABEL =
	"font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground";

/** A panel's lead paragraph. */
export const LEAD = "text-[12.5px] leading-normal text-muted-foreground break-words";

/** `.linkish` — a small bold link in the accent's ink. */
export const LINKISH =
	"inline-block text-accent-ink text-[12.5px] font-bold hover:underline underline-offset-[3px] rounded-full focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";
