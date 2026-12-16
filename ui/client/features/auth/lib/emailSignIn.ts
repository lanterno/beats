import { type CodeWaiting, keptInThisTab } from "./codeWaiting";

const kept = keptInThisTab<CodeWaiting>("beats.email-sign-in");

/** The sign-in by email this tab waits for a code to go on with. */
export const keepEmailSignIn = kept.keep;
export const emailSignInWaiting = kept.read;
/** When it is done with, and when anybody signs in some other way. */
export const forgetEmailSignIn = kept.forget;
