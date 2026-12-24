import assert from "node:assert/strict";
import { test } from "node:test";
import { webUrl } from "./webUrl";

test("the address somebody set comes before the daemon's, and no address is made up", () => {
	const daemon = { ok: true, web_url: "https://lifepete.com" };
	assert.equal(webUrl("", daemon), "https://lifepete.com");
	assert.equal(webUrl(undefined, daemon), "https://lifepete.com");
	assert.equal(webUrl(" https://beats.home ", daemon), "https://beats.home");
	assert.equal(webUrl("", { ok: true }), undefined); // before v0.10.0
	assert.equal(webUrl("", null), undefined); // not running
	assert.equal(webUrl("", { web_url: "file:///etc" }), undefined);
});
