// get_today: the day as a ring of 24 hours, noon at the top, and its sessions beside it.
const LISTED = 8;
const MIDDLE = 94;
const RADIUS = 70;

function draw(today) {
	const running = today.running_timer;
	const spans = today.sessions.map((s) => ({
		name: s.project_name ?? "A project you left",
		from: minuteOfDay(s.start),
		to: minuteOfDay(s.end),
		when: `${clock(s.start)} – ${clock(s.end)}`,
		minutes: s.duration_minutes,
	}));
	if (running?.counted_today)
		spans.push({
			name: running.project_name ?? "A project you left",
			from: minuteOfDay(running.started),
			to: minuteOfDay(today.now),
			when: `${clock(running.started)} – now`,
			minutes: running.minutes_so_far,
			open: true,
		});
	const hidden = Math.max(0, spans.length - LISTED);
	return [
		heading("Today", day(today.today, { weekday: "long", day: "numeric", month: "short" })),
		el(
			"div",
			{ class: "card" },
			el(
				"div",
				{ class: "day" },
				ring(spans, today),
				el(
					"div",
					null,
					spans.length === 0 && el("p", null, "Nothing tracked yet today."),
					hidden > 0 &&
						el("p", { class: "quiet" }, `The last ${LISTED} of ${spans.length} sessions`),
					el(
						"ul",
						{ class: "sessions" },
						spans.slice(hidden).map((s) => line(s, spans)),
					),
				),
			),
			running &&
				!running.counted_today &&
				el(
					"p",
					{ class: "quiet" },
					`A timer has run on ${running.project_name ?? "a project"} since ${day(running.started.slice(0, 10))}, ${clock(running.started)}. Its hours count on that day.`,
				),
			limited(today),
		),
	];
}

const at = (minute) => {
	const turn = (minute / 1440) * 2 * Math.PI + Math.PI;
	return [MIDDLE + RADIUS * Math.sin(turn), MIDDLE - RADIUS * Math.cos(turn)];
};

function ring(spans, today) {
	const hour = (n) => {
		const [x, y] = at(n * 60);
		const out = (v) => MIDDLE + ((v - MIDDLE) * 88) / RADIUS;
		return svg(
			"text",
			{ x: out(x), y: out(y) + 4, "text-anchor": n === 6 ? "end" : n === 18 ? "start" : "middle" },
			String(n % 24),
		);
	};
	const drawn = spans.map((span) => {
		// By its minutes where the clock says less: the hour that comes twice in autumn.
		const least = Math.max(span.to, span.from + Math.max(4, span.minutes));
		const [x1, y1] = at(span.from);
		const [x2, y2] = at(least);
		span.arc = svg("path", {
			class: "arc",
			d: `M${x1} ${y1}A${RADIUS} ${RADIUS} 0 ${least - span.from > 720 ? 1 : 0} 1 ${x2} ${y2}`,
		});
		span.arc.addEventListener("pointerenter", () => light(spans, span));
		span.arc.addEventListener("pointerleave", () => light(spans));
		return span.arc;
	});
	const [x, y] = at(minuteOfDay(today.now));
	return svg(
		"svg",
		{ viewBox: "0 0 188 188", role: "img", "aria-label": `${length(today.minutes_in_all)} today` },
		svg("circle", {
			cx: MIDDLE,
			cy: MIDDLE,
			r: RADIUS,
			fill: "none",
			stroke: "var(--track)",
			"stroke-width": 15,
		}),
		drawn,
		svg("circle", {
			cx: x,
			cy: y,
			r: 5,
			fill: "var(--ink)",
			stroke: "var(--card)",
			"stroke-width": 2,
		}),
		[0, 6, 12, 18].map(hour),
		svg(
			"text",
			{ class: "sum", x: MIDDLE, y: MIDDLE + 5, "text-anchor": "middle" },
			length(today.minutes_in_all),
		),
		svg("text", { x: MIDDLE, y: MIDDLE + 22, "text-anchor": "middle" }, "today"),
	);
}

function line(span, spans) {
	span.line = el(
		"li",
		null,
		el("span", { class: "num quiet" }, span.when),
		el("span", { class: "name" }, span.name),
		el("b", { class: "num" }, length(span.minutes)),
	);
	span.line.addEventListener("pointerenter", () => light(spans, span));
	span.line.addEventListener("pointerleave", () => light(spans));
	return span.line;
}

function light(spans, lit) {
	for (const span of spans) {
		span.arc.classList.toggle("dim", lit !== undefined && span !== lit);
		span.line?.classList.toggle("lit", span === lit);
	}
}
