/**
 * The months ('YYYY-MM') of the person's own that are approved on this project, whose days
 * are locked (docs/organisations.md). None on a personal project. The reads are those of the
 * rail's Organisation panel.
 */

import { useMemo } from "react";
import { useMemberships, useTimesheets } from "@/entities/organisation";
import type { ProjectWithDuration } from "@/entities/project";

export function useApprovedMonths(project: ProjectWithDuration): ReadonlySet<string> {
	const organisationId = project.organisation?.id;
	const { data: memberships } = useMemberships();
	const { data: sheets } = useTimesheets(organisationId ?? "", { enabled: !!organisationId });
	return useMemo(() => {
		// Somebody who decides is answered everybody's sheets.
		const me = memberships?.find((m) => m.organisation.id === organisationId)?.userId;
		return new Set(
			(sheets ?? [])
				.filter((s) => s.projectId === project.id && s.userId === me && s.status === "approved")
				.map((s) => s.month.slice(0, 7)),
		);
	}, [sheets, memberships, organisationId, project.id]);
}
