import assert from "node:assert/strict";
import { test } from "node:test";
import type { Day } from "../src/model.ts";
import { editNote, emptyNote, readNote, UnreadDay } from "../src/note.ts";

const NOTE = `# December

A sentence of my own.

\`\`\`work-hours
2026-12-01 08:00-12:00 12:30-17:10
2026-12-03 sick half 08:00-12:00
2026-12-07 22:00-06:00
\`\`\`

| My | table |
`;
const at = (from: number, to: number | null): Day => ({ spans: [{ from, to }] });

test("a month is read out of the block and out of nothing else", () => {
	const { days, unread } = readNote(`2026-12-30 vacation\n${NOTE}`, "2026-12");
	assert.deepEqual([...days.keys()], ["2026-12-01", "2026-12-03", "2026-12-07"]);
	assert.deepEqual(days.get("2026-12-03"), {
		spans: [{ from: 480, to: 720 }],
		off: "sick",
		half: true,
	});
	assert.deepEqual(unread, []);
	const other = readNote("```js\n2026-12-01 vacation\n```", "2026-12");
	assert.equal(other.days.size, 0);
});

test("what a phone makes of a dash is read too", () => {
	const lines = ["2026-12-01 8:00 – 12:00", "2026-12-02 08:00—12:00", "2026-12-03 08:00–"];
	const { days, unread } = readNote(["```work-hours", ...lines, "```"].join("\r\n"), "2026-12");
	assert.deepEqual(unread, []);
	assert.deepEqual([...days.values()], [at(480, 720), at(480, 720), at(480, null)]);
});

test("a line that makes no sense is said, with its place in the note", () => {
	const bad = [
		"2026-12-01 25:00-26:00",
		"2026-12-02 holiday",
		"2026-12-03",
		"2026-12-04 half",
		"2026-11-05 vacation",
		"2026-12-06 08:00-12:00-13:00",
		"2026-12-07 08:00-08:00",
		"lunch",
	];
	const { days, unread } = readNote(["", "```work-hours", ...bad, "```"].join("\n"), "2026-12");
	assert.equal(days.size, 0);
	assert.deepEqual(
		unread,
		bad.map((text, i) => ({ line: i + 3, text })),
	);
	const twice = "```work-hours\n2026-12-01 vacation\n2026-12-01 sick\n```";
	assert.equal(readNote(twice, "2026-12").unread.length, 1);
});

test("one day changes and the rest of the note stays as it was", () => {
	const line = "2026-12-01 08:00-12:00 12:30-17:10";
	assert.equal(
		editNote(NOTE, "2026-12-01", () => ({ spans: [], off: "vacation" })),
		NOTE.replace(line, "2026-12-01 vacation"),
	);
	assert.equal(
		editNote(NOTE, "2026-12-02", () => at(480, null)),
		NOTE.replace(line, `${line}\n2026-12-02 08:00-`),
	);
	assert.equal(
		editNote(NOTE, "2026-12-31", () => at(480, 720)),
		NOTE.replace("06:00\n", "06:00\n2026-12-31 08:00-12:00\n"),
	);
	assert.equal(
		editNote(NOTE, "2026-12-01", () => null),
		NOTE.replace(`${line}\n`, ""),
	);
	assert.equal(
		editNote(NOTE, "2026-12-02", () => null),
		NOTE,
	);
});

test("what is written is read back, the clock running beside later hours too", () => {
	const day: Day = {
		spans: [
			{ from: 480, to: null },
			{ from: 750, to: 1020 },
		],
		off: "other",
		half: true,
	};
	const note = editNote(emptyNote(), "2026-12-02", () => day);
	assert.deepEqual(readNote(note, "2026-12").days.get("2026-12-02"), day);
});

test("a note without the block gets one at its end", () => {
	const note = editNote("My month\n", "2026-12-02", () => ({ spans: [], off: "sick" }));
	assert.equal(note, "My month\n\n```work-hours\n2026-12-02 sick\n```\n");
});

test("a day whose line cannot be read is never written over", () => {
	const note = "```work-hours\n2026-12-02 8 to 5\n```";
	assert.throws(() => editNote(note, "2026-12-02", () => at(480, 720)), UnreadDay);
	const twice = "```work-hours\n2026-12-01 vacation\n2026-12-01 sick\n```";
	assert.throws(() => editNote(twice, "2026-12-01", () => null), UnreadDay);
});

test("a block in a callout or a list is read and written in its place there", () => {
	for (const [head, before] of [
		["> [!note]\n> ", "> "],
		["- ", "  "],
		["1. a\n   ", "   "],
	] as const) {
		const note = `${head}\`\`\`work-hours\n${before}2026-12-01 vacation\n${before}\`\`\``;
		assert.equal(readNote(note, "2026-12").days.size, 1, head);
		const line = `${before}2026-12-01 vacation`;
		assert.equal(
			editNote(note, "2026-12-02", () => ({ spans: [], off: "sick" })),
			note.replace(line, `${line}\n${before}2026-12-02 sick`),
		);
		assert.equal(
			editNote(note, "2026-12-01", () => ({ spans: [], off: "sick" })),
			note.replace("vacation", "sick"),
		);
	}
});

test("code in a sentence opens no block, and one left open does not swallow ours", () => {
	assert.equal(readNote(`\`\`\`js\`\`\` is code\n\n${NOTE}`, "2026-12").days.size, 3);
	const note = editNote("```\nfoo\n", "2026-12-02", () => at(480, 720));
	assert.equal(readNote(note, "2026-12").days.size, 1);
	assert.equal(note, "```\nfoo\n```\n\n```work-hours\n2026-12-02 08:00-12:00\n```\n");
});
