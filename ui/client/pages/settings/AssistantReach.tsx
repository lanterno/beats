/** What an assistant may read and change, in words, as the Assistants section lists it. */
import { useArchivedProjects, useProjects } from "@/entities/project";
import type { ApiMcpToken } from "@/shared/api";
import { describeChanges, describeReach } from "./assistantTokens";

/**
 * A token's reach in words: every project, or the ones it was given by name,
 * and what it may do there besides.
 */
export function TokenReach({ token }: { token: ApiMcpToken }) {
	const projectIds = token.project_ids;
	return (
		<p className="text-[11.5px] font-medium text-muted-foreground break-words">
			<ProjectsReach projectIds={projectIds} />
			{describeChanges(token).map((words) => ` · ${words}`)}
		</p>
	);
}

/** What it reads, in words alone. */
export function ProjectsReach({ projectIds }: { projectIds: string[] | null | undefined }) {
	return projectIds ? (
		<NamedReach projectIds={projectIds} />
	) : (
		describeReach(projectIds, new Map(), true)
	);
}

/** Apart from `ProjectsReach` so that the archived projects are read only for a limited token. */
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
