import type { SecondStepNeeded } from "../api/authApi";
import { keptInThisTab } from "./codeWaiting";

/** The sign-in this tab waits for a code from the authenticator app to finish. */
export interface SecondStepWaiting extends SecondStepNeeded {
	askedAt: number;
}

const kept = keptInThisTab<SecondStepWaiting>("beats.second-step");

export const keepSecondStep = kept.keep;
export const secondStepWaiting = kept.read;
/** When it is done with, and when anybody signs in some other way. */
export const forgetSecondStep = kept.forget;
