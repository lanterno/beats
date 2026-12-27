/**
 * Which of the person's own days on this project an approved month has locked
 * (docs/organisations.md): the project's own months, and on another project those
 * whose contract counts the hours here, or did when they were approved. Days the
 * person kept back when they connected the project are in no month. None on a
 * personal project. The reads are those of the rail's Organisation panel.
 */

import { useMemo } from "react";
import { useMemberships, useTimesheets } from "@/entities/organisation";
import { countingProject, type ProjectWithDuration, useProjects } from "@/entities/project";

export function useLockedDays(project: ProjectWithDuration): (dateIso: string) => boolean {
	const organisationId = project.organisation?.id;
	const countedBy = project.organisation?.countedBy;
	const privateBefore = project.organisation?.privateBefore ?? "";
	const { data: projects } = useProjects();
	const { data: memberships } = useMemberships();
	const { data: sheets } = useTimesheets(organisationId ?? "", { enabled: !!organisationId });
	const approved = useMemo(() => {
		// Somebody who decides is answered everybody's sheets.
		const me = memberships?.find((m) => m.organisation.id === organisationId)?.userId;
		return (sheets ?? []).filter((s) => s.userId === me && s.status === "approved");
	}, [sheets, memberships, organisationId]);
	return (dateIso) => {
		const inMonth = approved.filter((s) => s.month.slice(0, 7) === dateIso.slice(0, 7));
		if (inMonth.some((s) => s.projectId === project.id)) return true;
		if (dateIso < privateBefore) return false;
		// `countedBy` alone where that project is archived, and not in the list.
		const counting =
			countingProject(project, projects ?? [], dateIso)?.id ??
			(countedBy && dateIso >= countedBy.fromDay ? countedBy.projectId : undefined);
		return inMonth.some(
			(s) =>
				s.projectId === counting ||
				s.countedDays.some(
					(run) => run.projectId === project.id && run.first <= dateIso && dateIso <= run.last,
				),
		);
	};
}
