// get_ledger: the weeks' hours as columns against each goal, oldest first, and on a day job
// the balance each week closed at below them, on a scale of its own.
const LEFT = 34;
const HOURS_HIGH = 130;
const BALANCE_HIGH = 74;
const HEAD = 14;

function draw(ledger) {
	const weeks = [...ledger.weeks].reverse();
	const today = ledger.balance_today;
	const ended = ledger.balance_when_the_contract_ended;
	const plot = el("div", { class: "plot", tabindex: 0, role: "group" });
	plot.setAttribute("aria-label", "Hours a week. The arrow keys go from week to week.");
	const read = el("p", { class: "read", "aria-live": "polite" });
	const chart = { plot, read, weeks, picked: weeks.length - 1 };
	const pick = (i) => {
		chart.picked = Math.min(weeks.length - 1, Math.max(0, i));
		paint(chart);
	};
	plot.addEventListener("keydown", (e) => {
		const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
		if (!step) return;
		e.preventDefault();
		pick(chart.picked + step);
	});
	const point = (e) => {
		const across = e.clientX - plot.getBoundingClientRect().left - LEFT;
		pick(Math.floor(across / ((plot.clientWidth - LEFT) / weeks.length)));
	};
	plot.addEventListener("pointermove", point);
	plot.addEventListener("pointerdown", point);
	new ResizeObserver(() => paint(chart)).observe(plot);
	return [
		heading(ledger.project.project_name, weeks.length === 1 ? "One week" : `${weeks.length} weeks`),
		el(
			"div",
			{ class: "card" },
			today &&
				el(
					"p",
					null,
					el("span", { class: "big" }, balance(today.balance)),
					` today, counted since ${day(today.counted_since, { day: "numeric", month: "short", year: "numeric" })}`,
				),
			ledger.contract_ended_on &&
				el(
					"p",
					null,
					`The contract ended on ${day(ledger.contract_ended_on, { day: "numeric", month: "short", year: "numeric" })}`,
					ended && [" at ", balance(ended)],
					".",
				),
			ledger.contract_withheld && el("p", { class: "quiet" }, COUNTS_MORE),
			plot,
			read,
			limited(ledger),
		),
	];
}

/** A round number at or above the most hours, for the axis. */
function top(most) {
	return [5, 10, 20, 30, 40, 50, 60, 80, 100, 120, 168].find((n) => n >= most) ?? Math.ceil(most);
}

function paint(chart) {
	const { plot, weeks, picked } = chart;
	const wide = plot.clientWidth;
	if (!wide) return;
	const slot = (wide - LEFT) / weeks.length;
	const thick = Math.min(24, slot * 0.68);
	const most = top(Math.max(1, ...weeks.flatMap((w) => [w.worked_hours + others(w), w.goal_hours ?? 0])));
	const y = (h) => HEAD + HOURS_HIGH * (1 - h / most);
	const middle = (i) => LEFT + slot * (i + 0.5);
	// A label at the right edge ends there instead of running out of the frame.
	const inside = (x) =>
		x > wide - 24 ? { x: wide, "text-anchor": "end" } : { x, "text-anchor": "middle" };
	const closes = weeks.flatMap((w, i) =>
		w.balance_at_close ? [[i, w.balance_at_close.hours]] : [],
	);
	const under = HEAD + HOURS_HIGH + 22;
	const high = under + (closes.length > 0 ? 26 + BALANCE_HIGH : 0);
	const every = Math.ceil(46 / slot);
	const drawing = svg("svg", { width: wide, height: high, "aria-hidden": "true" });
	drawing.append(
		svg("rect", { class: "on", x: LEFT + slot * picked, y: 0, width: slot, height: high, rx: 6 }),
		...[0, most / 2, most].flatMap((h) => [
			svg("line", { class: "axis", x1: LEFT, x2: wide, y1: y(h), y2: y(h) }),
			svg("text", { x: LEFT - 6, y: y(h) + 4, "text-anchor": "end" }, `${h}`),
		]),
	);
	weeks.forEach((week, i) => {
		const from = middle(i) - thick / 2;
		const own = y(0) - y(week.worked_hours);
		const also = y(0) - y(others(week));
		// The hours on other projects stand on the project's own, and the rounded end is the upper one's.
		drawing.append(
			...[
				[own, 0, "col", also === 0],
				[also, own, "also", true],
			]
				.filter(([tall]) => tall > 0)
				.map(([tall, over, name, last]) =>
					svg("path", {
						class: week.in_progress ? `${name} now` : name,
						d: column(from, y(0) - over, thick, tall, last ? Math.min(4, tall, thick / 2) : 0),
					}),
				),
		);
		if (week.goal_hours !== null)
			drawing.append(
				svg("line", {
					class: "goal",
					x1: from - 3,
					x2: from + thick + 3,
					y1: y(week.goal_hours),
					y2: y(week.goal_hours),
				}),
			);
		// From the newest back, so that this week is always named.
		if ((weeks.length - 1 - i) % every === 0)
			drawing.append(
				svg(
					"text",
					{ class: "week", ...inside(middle(i)), y: HEAD + HOURS_HIGH + 16 },
					day(week.week_of),
				),
			);
	});
	if (closes.length > 0) drawing.append(...closeLine(closes, { under, wide, middle, inside }));
	plot.replaceChildren(drawing, el("p", { class: "quiet" }, legend(weeks, closes)));
	thin(drawing);
	chart.read.replaceChildren(...inWords(weeks[picked]));
}

/** A column up from `foot`, its two upper corners rounded. */
function column(from, foot, thick, tall, round) {
	return `M${from} ${foot}v${-(tall - round)}q0 ${-round} ${round} ${-round}h${thick - 2 * round}q${round} 0 ${round} ${round}v${tall - round}z`;
}

/** Without the dates that would run into the one after them: how long they are is the language's. */
function thin(drawing) {
	let next = Infinity;
	for (const label of [...drawing.querySelectorAll(".week")].reverse()) {
		const { left, right } = label.getBoundingClientRect();
		if (right + 6 > next) label.remove();
		else next = left;
	}
}

function legend(weeks, closes) {
	const goal = weeks.some((w) => w.goal_hours !== null) && "the line across is the goal";
	const below = closes.length > 0 && "below, the balance each week closed at";
	const above =
		weeks.some((w) => others(w) > 0) &&
		"in blue, those on the organisation's other projects that the contract counts";
	return `${["Hours a week", above, goal, below].filter(Boolean).join("; ")}.`;
}

function closeLine(closes, { under, wide, middle, inside }) {
	const values = closes.map(([, hours]) => hours);
	const least = Math.min(0, ...values);
	const range = Math.max(0, ...values) - least || 1;
	const y = (h) => under + 18 + (BALANCE_HIGH - 8) * (1 - (h - least) / range);
	const [last, final] = closes[closes.length - 1];
	return [
		svg("line", { class: "zero", x1: LEFT, x2: wide, y1: y(0), y2: y(0) }),
		svg("text", { x: LEFT - 6, y: y(0) + 4, "text-anchor": "end" }, "0"),
		// Broken where a week has no close, since the balance stood still there. The h0 leaves a dot
		// for a week alone between two such.
		svg("path", {
			class: "close",
			d: closes
				.map(([i, h], n) => `${closes[n - 1]?.[0] === i - 1 ? "L" : "M"}${middle(i)} ${y(h)}h0`)
				.join(""),
		}),
		// Beads where they have room, else the last alone.
		(middle(1) - middle(0) < 18 ? closes.slice(-1) : closes).map(([i, h]) =>
			svg("circle", { class: "dot", cx: middle(i), cy: y(h), r: 4 }),
		),
		svg("text", { class: "label", ...inside(middle(last)), y: y(final) - 9 }, signed(final)),
	].flat();
}

function inWords(week) {
	const goal = week.goal_hours;
	const what = week.goal_type === "cap" ? " cap" : "";
	const moved = week.balance_moved_hours;
	const reasons = [
		...week.days_off.map(
			(d) => `${day(d.date, { weekday: "short", day: "numeric" })}: ${d.reason}`,
		),
		...week.adjustments.map((a) => `Balance adjusted by ${signed(a.moved_balance_by_hours)}`),
	];
	return [
		el("b", null, `${day(week.week_of)} – ${day(week.week_of, undefined, 6)}`),
		week.in_progress ? ", so far: " : ": ",
		el("b", { class: "num" }, hours(week.worked_hours)),
		others(week) > 0 && ` and ${hours(others(week))} on other projects`,
		goal !== null && ` of ${hours(goal)}${what}`,
		moved !== null && `, balance moved ${signed(moved)}`,
		week.balance_at_close && [", closing at ", balance(week.balance_at_close)],
		".",
		reasons.length > 0 && ` ${reasons.join("; ")}.`,
	]
		.flat()
		.filter(Boolean);
}
