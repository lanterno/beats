/** A marketing plan, whole and made up, for the days of `days.ts`. */

import type { Plan, PlanBet, PlanPlace, PlanStep } from "@/shared/api/schema";
import type { Whole } from "./days";

const LONG_LINK =
	"https://addons.stadtwerke-musterstadt.example/entwickler/einreichung/zeiterfassung-fuer-alle";

const step = (
	over: Partial<Whole<PlanStep>> & Pick<PlanStep, "id" | "title">,
): Whole<PlanStep> => ({
	bet: "stay",
	why: "People look for a timer where they get their other tools.",
	holder: "owner",
	other: null,
	minutes: null,
	week: "2026-12-21",
	waits_for: [],
	stands: null,
	place: null,
	link: null,
	words: [],
	facts: [],
	state: "waiting",
	out_on: null,
	answers: [],
	...over,
});

const bet = (over: Partial<Whole<PlanBet>> & Pick<PlanBet, "id" | "title">): Whole<PlanBet> => ({
	whom: "Whoever comes by themselves",
	count: "regulars",
	counts_from: "2026-12-01",
	now: 3,
	go: 8,
	between: "We work on their first week.",
	stop: 2,
	at_least: 50,
	come: 31,
	read_from: "2026-12-20",
	decide_on: "2027-02-01",
	state: "running",
	why: "Nothing else matters if nobody stays.",
	...over,
});

const place = (
	over: Partial<Whole<PlanPlace>> & Pick<PlanPlace, "id" | "name">,
): Whole<PlanPlace> => ({
	url: LONG_LINK,
	who_writes: "claude_drafts",
	rules: ["Five pictures at most, each 1280 by 800", "No prices in the name"],
	not_before: null,
	read_on: "2026-12-19",
	...over,
});

export const plan: Whole<Plan> = {
	format: 1,
	written_at: "2026-12-20T09:00:00Z",
	minutes_a_week: 90,
	note: [
		"Nine people signed up, usually two.",
		"Most came on the day the comparison went out, and four came back.",
	],
	figures: ["61 visits", "9 signed up", "4 came back", "3 regulars"],
	bets: [
		bet({ id: "stay", title: "People who stay" }),
		bet({
			id: "teams",
			title: "Teams that would switch",
			count: "teams",
			now: null,
			go: 2,
			stop: null,
			at_least: null,
			come: null,
		}),
	],
	steps: [
		step({
			id: "pictures",
			title: "Pictures for the store",
			holder: "claude",
			week: "2026-12-14",
			state: "done",
			out_on: "2026-12-18",
		}),
		step({
			id: "picture",
			title: "Is this picture right?",
			minutes: 5,
			state: "ready",
			answers: [
				{ key: "use", label: "Use it", recommended: true },
				{ key: "another", label: "Another one", recommended: false },
			],
		}),
		step({
			id: "store",
			title: "Send the timer to the store",
			minutes: 35,
			state: "ready",
			place: "store",
			link: LONG_LINK,
			words: [
				{ label: "Name", text: "A timer for your working day" },
				{
					label: "Description",
					text: "Press start when you begin and stop when you are done.\n\nYour hours stay in this browser until you make an account, and only then does anybody else hold them.",
				},
			],
			answers: [
				{ key: "out", label: "It is out", recommended: true },
				{ key: "later", label: "Not this week", recommended: false },
				{ key: "back", label: "Something is wrong", recommended: false },
			],
		}),
		step({ id: "overtime", title: "The page on overtime", holder: "claude", state: "ready" }),
		step({
			id: "review",
			title: "The review of the first version",
			holder: "other",
			other: "The other store",
			state: "ready",
			stands: "Day 2 of about 3, and then a second look by a person",
		}),
		step({
			id: "forum",
			title: "Tell a forum for freelancers",
			minutes: 75,
			week: "2026-12-28",
			waits_for: ["store"],
			place: "forum",
			facts: [{ text: "Three commands to a running timer", source: "README.md" }],
		}),
		step({ id: "decide", title: "Go on, change or stop", minutes: 15, week: "2027-02-01" }),
		step({ id: "german", title: "The same in German", holder: "claude", week: null }),
	],
	places: [
		place({ id: "store", name: "A browser's store" }),
		place({
			id: "forum",
			name: "A forum for freelancers",
			who_writes: "owner",
			rules: ["No link in a first post"],
			not_before: "2026-12-28",
		}),
	],
	words: [
		{
			id: "line",
			label: "In one line",
			text: "A timer for your working day that knows your contract.",
			proof: "docs/work-contracts.md",
		},
		{ id: "price", label: "The price", text: "Free for one person.", proof: null },
	],
};
