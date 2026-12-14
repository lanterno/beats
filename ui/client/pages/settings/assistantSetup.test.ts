import { describe, expect, it } from "vitest";
import { claudeCodeCommand, mcpServerUrl } from "./assistantSetup";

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
