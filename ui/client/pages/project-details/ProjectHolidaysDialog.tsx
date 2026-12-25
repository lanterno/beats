/**
 * ProjectHolidaysDialog — the Holidays dialog on the project page: the
 * project's own calendar, and a save through the member's own contract route.
 */

import { useState } from "react";
import { toast } from "sonner";
import type { Contract, Project } from "@/entities/project";
import {
	HolidaysDialog,
	toApiContract,
	useProjectHolidays,
	useUpdateContract,
} from "@/entities/project";

export interface ProjectHolidaysDialogProps {
	project: Pick<Project, "id" | "organisation"> & { contract: Contract };
	todayIso: string;
	onClose: () => void;
}

export function ProjectHolidaysDialog({ project, todayIso, onClose }: ProjectHolidaysDialogProps) {
	const [year, setYear] = useState(Number(todayIso.slice(0, 4)));
	const { data, isLoading, error } = useProjectHolidays(project.id, year, {
		includeNotGiven: true,
	});
	const update = useUpdateContract();

	return (
		<HolidaysDialog
			contract={project.contract}
			year={year}
			onYear={setYear}
			calendar={{ holidays: data, loading: isLoading, error }}
			nameReader={project.organisation?.name}
			saving={update.isPending}
			onSave={(contract, onError) =>
				update.mutate(
					{ projectId: project.id, contract: toApiContract(contract) },
					{
						onSuccess: () => {
							toast.success("Holidays saved");
							onClose();
						},
						onError,
					},
				)
			}
			onClose={onClose}
		/>
	);
}
