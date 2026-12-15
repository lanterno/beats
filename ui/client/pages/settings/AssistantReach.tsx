/**
 * What an assistant may read and change, as the Assistants section asks it and
 * says it: the pill of a choice, the checklist of projects, and a token's reach
 * in words.
 */
import { OrganisationMark } from "@/entities/organisation";
import {
	type ProjectWithDuration,
	sortProjectsForList,
	useArchivedProjects,
	useProjects,
	visibleProjects,
} from "@/entities/project";
import type { ApiMcpToken } from "@/shared/api";
import { cn } from "@/shared/lib";
import { changesTimer, describeReach } from "./assistantTokens";
import { LEAD, LIST } from "./styles";

/** One answer to a question of the new token's form, pressed when it is the one given. */
export function ChoicePill({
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
				"px-3 py-1 rounded-full text-xs font-bold transition-colors",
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
export function ProjectChecklist({
	projects,
	failed,
	picked,
	onToggle,
}: {
	projects: ProjectWithDuration[] | undefined;
	failed: boolean;
	picked: ReadonlySet<string>;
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
		<ul aria-label="Projects it may read" className={cn(LIST, "max-h-60 overflow-y-auto")}>
			{offered.map((p) => (
				<li key={p.id}>
					<label className="flex items-center gap-2.5 py-2 text-[12.5px] font-medium text-foreground cursor-pointer">
						<input
							type="checkbox"
							checked={picked.has(p.id)}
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

/**
 * A token's reach in words: every project, or the ones it was given by name,
 * and the timer if it may start and stop it.
 */
export function TokenReach({ token }: { token: ApiMcpToken }) {
	const projectIds = token.project_ids;
	return (
		<p className="text-[11.5px] font-medium text-muted-foreground break-words">
			{projectIds ? (
				<NamedReach projectIds={projectIds} />
			) : (
				describeReach(projectIds, new Map(), true)
			)}
			{changesTimer(token) && ` · can start and stop your timer${projectIds ? " there" : ""}`}
		</p>
	);
}

/** Apart from `TokenReach` so that the archived projects are read only for a limited token. */
function NamedReach({ projectIds }: { projectIds: string[] }) {
	const { names, complete } = useProjectNames();
	return describeReach(projectIds, names, complete);
}

/**
 * The names of the person's projects by id, archived ones included. Until
 * `complete`, an id with no name is one not known yet; after it, one that is gone.
 */
export function useProjectNames(): { names: ReadonlyMap<string, string>; complete: boolean } {
	const active = useProjects().data;
	const archived = useArchivedProjects().data;
	return {
		names: new Map([...(active ?? []), ...(archived ?? [])].map((p) => [p.id, p.name])),
		complete: active !== undefined && archived !== undefined,
	};
}
