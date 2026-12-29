/**
 * What an organisation pays after the beta, in whole euros a month for each seat
 * (docs/pricing.md): the one place the home page, the page about teams and an owner's Seats
 * panel take it from. The words around it, "up to five people", are each page's own.
 */
export const SEAT_PRICE = { yearly: 8, monthly: 10 } as const;

/** Up to here every seat is free. From the next one on, every seat is paid. */
export const FREE_SEATS = 5;
