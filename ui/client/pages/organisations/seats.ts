import { FREE_SEATS, SEAT_PRICE } from "@/shared/config";

/**
 * What so many seats cost a month after the beta, in whole euros, with a yearly bill
 * and with a monthly one; null while they are free. One past the free ones makes all
 * of them paid, those too (docs/pricing.md).
 */
export function seatsCost(count: number): { yearly: number; monthly: number } | null {
	if (count <= FREE_SEATS) return null;
	return { yearly: count * SEAT_PRICE.yearly, monthly: count * SEAT_PRICE.monthly };
}

/** "€1,040" */
export function euros(amount: number): string {
	return `€${amount.toLocaleString("en-US")}`;
}

/** "1 seat", "1,040 seats" */
export function seats(count: number): string {
	return count === 1 ? "1 seat" : `${count.toLocaleString("en-US")} seats`;
}
