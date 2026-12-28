import { describe, expect, it } from "vitest";
import { euros, seatsCost } from "./seats";

describe("seatsCost", () => {
	it("is nothing for five, and for six the price of six", () => {
		expect(seatsCost(1)).toBeNull();
		expect(seatsCost(5)).toBeNull();
		expect(seatsCost(6)).toEqual({ yearly: 48, monthly: 60 });
		expect(euros(seatsCost(130)?.yearly ?? 0)).toBe("€1,040");
	});
});
