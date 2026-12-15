import { describe, expect, it } from "vitest";
import { describeChange } from "./assistantChanges";

describe("describeChange", () => {
	it("says something of a change it does not know", () => {
		const change = { action: "note.unheard_of", project_id: "a", from_project_id: null };
		expect(describeChange(change, () => "Acme")).toBe("made a change on Acme");
	});
});
