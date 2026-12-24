/**
 * A month to print (docs/work-contracts.md, "The month, printed"): the API's
 * sheet, a day job's own or each of an organisation's. Every figure is the
 * API's; `model.ts` only puts one into the cells of the paper.
 */
export { dayOffText, hoursCell, minuteIn, signedHours } from "./model";
export type { MonthSheet, SheetDay } from "./queries";
export { useOrganisationSheets, useOwnSheet } from "./queries";
