/**
 * What the person lets an assistant do, as one set of choices: which projects,
 * what besides reading, and for how long. Nothing is typed, and everything but
 * reading is off until it is picked.
 */
import { OrganisationMark } from "@/entities/organisation";
import { type ProjectWithDuration, sortProjectsForList, visibleProjects } from "@/entities/project";
import { cn } from "@/shared/lib";
import type { AccessChoicesState, Change, Lifetime } from "./useAccessChoices";

const LABEL =
	"font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground float-left mr-1";
const LEAD = "text-[12.5px] leading-normal text-muted-foreground";

/** The API's three. */
const LIFETIMES: readonly { days: Lifetime; label: string }[] = [
	{ days: 30, label: "30 days" },
	{ days: 90, label: "90 days" },
	{ days: 365, label: "A year" },
];

const CHANGES: readonly { change: Change; label: string }[] = [
	{ change: "write:timer", label: "Start and stop my timer" },
	{ change: "write:notes", label: "Leave notes" },
	{ change: "write:time", label: "Ask to change my hours" },
];

/**
 * The choices themselves. `asked` holds the scopes an assistant asked for, and
 * then only those can be switched on; left out, each can.
 */
export function AccessChoices({
	choices,
	asked,
}: {
	choices: AccessChoicesState;
	asked?: readonly string[];
}) {
	const offered = CHANGES.filter((c) => asked?.includes(c.change) ?? true);
	const { choice, change } = choices;
	const { changes } = choice;

	return (
		<>
			<ProjectsChoice
				choices={choices}
				limitedTo="It can't see your focus, score, patterns or nudges, which take in all your work."
			/>
			{offered.length > 0 && (
				<fieldset className="flex flex-wrap items-center gap-2">
					<legend className={LABEL}>Also let it</legend>
					{offered.map((c) => (
						<ChoicePill
							key={c.change}
							label={c.label}
							chosen={changes.includes(c.change)}
							onChoose={() => change({ changes: toggle(changes, c.change) })}
						/>
					))}
					<div className={cn(LEAD, "basis-full space-y-1")}>
						{changes.length === 0 && (
							<p>
								{offered.length === 1
									? "With this off, it only reads."
									: `With ${offered.length === 2 ? "both" : "all three"} off, it only reads.`}
							</p>
						)}
						{changes.includes("write:notes") && (
							<p>
								Its notes are for you and for the assistant that works there next. You can delete
								any of them.
							</p>
						)}
						{changes.includes("write:time") && (
							<p>
								It can ask to add a past session, a day off or a week's targets. Nothing is written
								until you approve it here.
							</p>
						)}
						{changes.length === 1 && changes[0] === "write:timer" && (
							<p>It can't change anything else.</p>
						)}
					</div>
				</fieldset>
			)}
			<LifetimeChoice choices={choices} />
		</>
	);
}

const toggle = <T,>(list: readonly T[], item: T) =>
	list.includes(item) ? list.filter((i) => i !== item) : [...list, item];

/** Every project or some, and which. `limitedTo` says what else the second takes away. */
export function ProjectsChoice({
	choices: { choice, projects, change },
	limitedTo,
}: {
	choices: AccessChoicesState;
	limitedTo?: string;
}) {
	const { limited, picked } = choice;
	return (
		<>
			<fieldset className="flex flex-wrap items-center gap-2">
				<legend className={LABEL}>On</legend>
				<ChoicePill
					label="Every project"
					chosen={!limited}
					onChoose={() => change({ limited: false })}
				/>
				<ChoicePill label="Only some" chosen={limited} onChoose={() => change({ limited: true })} />
			</fieldset>
			{limited && (
				<div className="space-y-2">
					{limitedTo && <p className={LEAD}>{limitedTo}</p>}
					<ProjectChecklist
						projects={projects.data}
						failed={projects.isError}
						picked={picked}
						onToggle={(id) => change({ picked: toggle(picked, id) })}
					/>
				</div>
			)}
		</>
	);
}

export function LifetimeChoice({ choices: { choice, change } }: { choices: AccessChoicesState }) {
	return (
		<fieldset className="flex flex-wrap items-center gap-2">
			<legend className={LABEL}>Works for</legend>
			{LIFETIMES.map((l) => (
				<ChoicePill
					key={l.days}
					label={l.label}
					chosen={choice.lifetime === l.days}
					onChoose={() => change({ lifetime: l.days })}
				/>
			))}
		</fieldset>
	);
}

/** A choice, pressed when it is made: one answer of several, or a switch of its own. */
function ChoicePill({
	label,
	chosen,
	onChoose,
}: {
	label: string;
	chosen: boolean;
	onChoose: () => void;
}) {
	return (
		<button
			type="button"
			onClick={onChoose}
			aria-pressed={chosen}
			className={cn(
				"px-3 py-1 rounded-full text-xs font-bold transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
				chosen
					? "bg-accent text-accent-foreground"
					: "bg-secondary text-foreground hover:bg-sidebar-accent",
			)}
		>
			{label}
		</button>
	);
}

/** The person's projects to tick, archived ones left out. */
function ProjectChecklist({
	projects,
	failed,
	picked,
	onToggle,
}: {
	projects: ProjectWithDuration[] | undefined;
	failed: boolean;
	picked: readonly string[];
	onToggle: (id: string) => void;
}) {
	if (!projects) {
		return (
			<p className={LEAD}>
				{failed ? "Your projects couldn't be loaded, so none can be picked." : "Loading..."}
			</p>
		);
	}
	const offered = sortProjectsForList(visibleProjects(projects));
	if (offered.length === 0) return <p className={LEAD}>You have no projects to pick from.</p>;
	return (
		<ul
			aria-label="Projects it may read"
			className="divide-y divide-border max-h-60 overflow-y-auto"
		>
			{offered.map((p) => (
				<li key={p.id}>
					<label className="flex items-center gap-2.5 py-2 text-[12.5px] font-medium text-foreground cursor-pointer">
						<input
							type="checkbox"
							checked={picked.includes(p.id)}
							onChange={() => onToggle(p.id)}
							className="w-3.5 h-3.5 shrink-0 accent-accent"
						/>
						<span
							className="w-2 h-2 rounded-full shrink-0"
							style={{ backgroundColor: p.color }}
							aria-hidden
						/>
						<span className="truncate min-w-0">{p.name}</span>
						{p.organisation && (
							<OrganisationMark
								name={p.organisation.name}
								logoUrl={p.organisation.logoUrl}
								tileOnly
								className="shrink-0"
							/>
						)}
					</label>
				</li>
			))}
		</ul>
	);
}
