import { useState } from "react";
import { useProjects, visibleProjects } from "@/entities/project";
import type { Schemas } from "@/shared/api";

type Allowed = Schemas["McpTokenCreate"];

export type Lifetime = Allowed["lifetime_days"];

/** What an assistant may be let do besides read, each on its own. */
export type Change = Exclude<NonNullable<Allowed["scopes"]>[number], "read">;

/** The choices as they stand on the page, finished or not. */
export interface AccessChoice {
	lifetime: Lifetime;
	changes: readonly Change[];
	/** Only some projects, those `picked`; a pick made before going back to every one is kept. */
	limited: boolean;
	picked: readonly string[];
}

/** Reading, on every project, for 90 days: the least it can be let do, and what is sent if nothing is touched. */
const UNTOUCHED: AccessChoice = { lifetime: 90, changes: [], limited: false, picked: [] };

/** The choices as they are sent: `projectIds` null for every project. */
export interface Access {
	lifetime: Lifetime;
	changes: readonly Change[];
	projectIds: string[] | null;
}

/**
 * The choices of `AccessChoices`, starting from `initial` if there is one.
 * `access` is null while they cannot be sent: some projects, and none picked.
 */
export function useAccessChoices(initial?: AccessChoice | null) {
	const [choice, setChoice] = useState<AccessChoice>(initial ?? UNTOUCHED);
	const projects = useProjects();

	// Only what is on the list: a project archived since it was ticked is not sent.
	const chosen = visibleProjects(projects.data).filter((p) => choice.picked.includes(p.id));
	const access: Access | null =
		choice.limited && chosen.length === 0
			? null
			: {
					lifetime: choice.lifetime,
					changes: choice.changes,
					projectIds: choice.limited ? chosen.map((p) => p.id) : null,
				};

	return {
		choice,
		access,
		projects,
		change: (part: Partial<AccessChoice>) => setChoice((prev) => ({ ...prev, ...part })),
		reset: () => setChoice(UNTOUCHED),
	};
}

export type AccessChoicesState = ReturnType<typeof useAccessChoices>;
