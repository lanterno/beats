// get_week: each project's hours on one scale, with its goal as a mark across the bar, and after
// them those on the organisation's other projects that its contract counts.
function draw(week) {
	const most = Math.max(
		1,
		...week.projects.flatMap((p) => [p.worked_hours + others(p), p.goal_hours ?? 0]),
	);
	// The minutes the rows show, so that the sum is theirs. Those from other projects are in those
	// projects' own rows, where they are still on the list.
	const all = week.projects.reduce((sum, p) => sum + Math.round(p.worked_hours * 60), 0);
	// A day job with nothing to do this week has no row, and still its balance.
	const resting = week.contracts.filter(
		(c) => c.overtime_balance && !week.projects.some((p) => p.project_id === c.project_id),
	);
	const unread = week.left_out.filter((p) => p.reason !== "no hours and no goal this week");
	return [
		heading("This week", `${day(week.week_of)} – ${day(week.week_of, undefined, 6)}`),
		el(
			"div",
			{ class: "card" },
			week.projects.length > 0
				? el("p", null, el("span", { class: "big" }, length(all)), " so far")
				: el("p", null, "No hours and no goals this week."),
			week.projects.length > 0 &&
				el(
					"ul",
					{ class: "rows" },
					week.projects.map((p) => projectRow(p, week, most)),
				),
			resting.map((c) =>
				el("p", { class: "quiet" }, `${c.project_name}: balance `, balance(c.overtime_balance)),
			),
			unread.map((p) => el("p", { class: "quiet" }, `${p.project_name}: ${p.reason}`)),
			limited(week),
		),
	];
}

function projectRow(project, week, most) {
	const share = (h) => `width:${(h / most) * 100}%`;
	const { worked_hours: worked, goal_hours: goal } = project;
	const cap = project.goal_type === "cap";
	const past = cap && goal !== null && worked > goal;
	const contract = week.contracts.find((c) => c.project_id === project.project_id);
	return el(
		"li",
		null,
		el(
			"div",
			{ class: "row" },
			el("span", { class: "name" }, project.project_name),
			el(
				"span",
				{ class: "num" },
				el("b", null, hours(worked)),
				goal !== null && ` of ${hours(goal)}`,
			),
		),
		el(
			"div",
			{ class: "bar", "aria-hidden": "true" },
			goal !== null && el("i", { class: "to", style: share(goal) }),
			others(project) > 0 && el("i", { class: "also", style: share(worked + others(project)) }),
			worked > 0 && el("i", { class: past ? "too" : "did", style: share(worked) }),
			goal !== null &&
				el("i", { class: "goal", style: `left:calc(${(goal / most) * 100}% - 2px)` }),
		),
		el(
			"div",
			{ class: "row quiet" },
			el("span", null, state(project, cap, past)),
			contract?.overtime_balance &&
				el("span", null, "Balance ", balance(contract.overtime_balance)),
		),
	);
}

function state(project, cap, past) {
	if (project.contract_withheld) return COUNTS_MORE;
	if (project.goal_hours === null) return "No goal";
	if (past) return `${hours(project.worked_hours - project.goal_hours)} past the cap`;
	if (cap) return `${hours(project.goal_hours - project.worked_hours)} under the cap`;
	const left = project.goal_met ? "Met" : project.left_hours && `${hours(project.left_hours)} left`;
	const partly = project.counts_only_the_contracts_days && "the contract covers part of this week";
	const elsewhere =
		others(project) > 0 && `with ${hours(others(project))} on the organisation's other projects`;
	return [left, elsewhere, partly].filter(Boolean).join(", ");
}
