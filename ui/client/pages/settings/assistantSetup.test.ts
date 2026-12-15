import { describe, expect, it } from "vitest";
import { claudeCodeCommand, mcpServerUrl, tokenEnd } from "./assistantSetup";

describe("mcpServerUrl", () => {
	it("carries the timezone with its slash readable", () => {
		expect(mcpServerUrl("https://api.lifepete.com", "Europe/Berlin")).toBe(
			"https://api.lifepete.com/api/mcp?tz=Europe/Berlin",
		);
	});

	it("encodes a plus, which a query would read as a space", () => {
		expect(mcpServerUrl("https://api.lifepete.com", "Etc/GMT+1")).toBe(
			"https://api.lifepete.com/api/mcp?tz=Etc/GMT%2B1",
		);
	});

	it("joins an API base given with a trailing slash", () => {
		expect(mcpServerUrl("http://home.lan:6008/", "UTC")).toBe(
			"http://home.lan:6008/api/mcp?tz=UTC",
		);
	});
});

describe("claudeCodeCommand", () => {
	it("quotes the URL, whose query a shell would otherwise read", () => {
		expect(claudeCodeCommand("https://x/api/mcp?tz=UTC", "lpm_abc")).toBe(
			'claude mcp add --transport http lifepete "https://x/api/mcp?tz=UTC" --header "Authorization: Bearer lpm_abc"',
		);
	});
});

describe("tokenEnd", () => {
	it("names the lifetime's UTC day, as the list does, whatever the local day", () => {
		// 90 days made at 20:00 UTC: the idle deadline is midnight UTC of the
		// same day the lifetime ends on, so there is one day and no second rule.
		expect(tokenEnd({ expires_at: "2027-03-15T20:00:00Z", expires_on: "2027-03-15" })).toEqual({
			day: "2027-03-15",
			orIdle: false,
		});
	});

	it("adds the idle rule when the lifetime outlasts it", () => {
		expect(tokenEnd({ expires_at: "2027-12-15T20:00:00Z", expires_on: "2027-03-15" })).toEqual({
			day: "2027-12-15",
			orIdle: true,
		});
	});

	it("says nothing for an API that predates lifetimes", () => {
		expect(tokenEnd({})).toBeNull();
	});
});
