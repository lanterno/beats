/** The heading of a step on the way in, which takes the focus as it comes up. */
export const TITLE =
	"outline-hidden text-center font-heading text-2xl font-extrabold text-foreground tracking-[-0.01em] text-balance";

export const LABEL =
	"block font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground mb-[5px]";

export const FIELD =
	"w-full rounded-xl bg-secondary py-2.5 px-3 text-foreground placeholder:text-muted-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent";

/** A paragraph that explains what stands beside it. */
export const LEAD = "text-[12.5px] leading-normal text-muted-foreground";

/** A small link in the accent's ink. */
export const LINKISH =
	"text-accent-ink text-[12.5px] font-bold hover:underline underline-offset-[3px] rounded-full disabled:opacity-40 aria-disabled:opacity-40 focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";

/** A small link that does not call for attention. */
export const LINKISH_QUIET =
	"text-[12.5px] font-bold text-muted-foreground hover:text-foreground transition-colors rounded-full disabled:hover:text-muted-foreground focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";
