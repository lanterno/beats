/**
 * ManagedHolidaysDialog — the Holidays dialog on a contract the organisation
 * manages. The project's own calendar is the member's to read, so the region's
 * public holidays come from the reference data every session can read, and
 * which of them are given from the contract itself.
 */

import { useState } from "react";
import type { Contract } from "@/entities/project";
import { HolidaysDialog, useRegionCalendar } from "@/entities/project";
import { todayIso } from "@/shared/lib";

export interface ManagedHolidaysDialogProps {
	contract: Contract;
	saving: boolean;
	onSave: (contract: Contract, onError: (err: unknown) => void) => void;
	onClose: () => void;
}

export function ManagedHolidaysDialog({
	contract,
	saving,
	onSave,
	onClose,
}: ManagedHolidaysDialogProps) {
	const [year, setYear] = useState(Number(todayIso().slice(0, 4)));
	const calendar = useRegionCalendar(
		contract.holidayCountry ?? "",
		contract.holidaySubdivision ?? "",
		[year],
	);
	const holidays =
		calendar.status === "success"
			? [...calendar.holidays].map(([date, name]) => ({
					date,
					name,
					source: "region" as const,
					given: !contract.holidaysNotGiven.includes(date),
				}))
			: undefined;

	return (
		<HolidaysDialog
			contract={contract}
			year={year}
			onYear={setYear}
			calendar={{
				holidays,
				loading: calendar.status === "pending",
				error: calendar.status === "error",
			}}
			saving={saving}
			onSave={onSave}
			onClose={onClose}
		/>
	);
}
