import { expect, it } from "vitest";
import { pairCommand } from "./pairCommand";

it.each([
	["https://api.lifepete.com", "https://lifepete.com", "beatsd pair ABC234"],
	["https://beats.home", "https://beats.home", "beatsd pair ABC234 --server https://beats.home"],
	[
		"http://localhost:7999",
		"http://localhost:8080",
		"beatsd pair ABC234 --server http://localhost:7999 --web http://localhost:8080",
	],
])("names the server when it is not lifepete.com: %s", (api, web, command) => {
	expect(pairCommand("ABC234", api, web)).toBe(command);
});
