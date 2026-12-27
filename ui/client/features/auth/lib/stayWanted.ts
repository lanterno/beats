import { keptInThisTab } from "./codeWaiting";

/**
 * That somebody ticked *Stay signed in on this device* before they signed in. Kept in
 * this tab, since a provider's page or a code by mail may come between, and for as long as
 * the page is open, since the box shows it for so long.
 */
let ticked = false;
const kept = keptInThisTab<{ askedAt: number }>("beats.stay-signed-in");

export const stayWanted = () => ticked || kept.read() !== null;

export function wantToStay(wanted: boolean): void {
	ticked = wanted;
	if (wanted) kept.keep({ askedAt: Date.now() });
	else kept.forget();
}
