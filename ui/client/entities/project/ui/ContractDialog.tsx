/**
 * ContractDialog — a whole contract in one dialog, for an organisation that manages
 * it: set up with its first term, or, once there is one, everything around the terms.
 * The member's own way to the same fields is the project form, which hides them while
 * the contract is managed. Terms of a contract that has some are edited one by one
 * (ContractTermDialog), where a correction and a change from a date are two things.
 */

import { useState } from "react";
import { apiFieldErrors, describeError } from "@/shared/api";
import { Button, Dialog } from "@/shared/ui";
import { useHolidayRegions } from "../api";
import type { Contract, ContractFieldErrors, ContractFrameValues } from "../model";
import {
	contractFieldErrors,
	contractFrameDefaults,
	contractFromForm,
	termFormDefaults,
	termFromForm,
	validateContractFrame,
	validateTerm,
} from "../model";
import { ContractFrameFields, regionName } from "./ContractFrameFields";
import { ContractTermFields } from "./ContractTermFields";
import { RevivedNotGivenNotice } from "./RevivedNotGivenNotice";

export interface ContractDialogProps {
	title: string;
	/** The contract there is; one is set up without it. */
	contract?: Contract;
	/** Where a new one starts: the organisation's region. */
	region?: Pick<ContractFrameValues, "holidayCountry" | "holidaySubdivision">;
	submitting: boolean;
	onClose: () => void;
	/** Hands the contract over; `onError` brings a failed save back to the inputs. */
	onSave: (contract: Contract, onError: (err: unknown) => void) => void;
}

const NO_ERRORS: ContractFieldErrors = { term: {}, frame: {}, general: [] };

export function ContractDialog({
	title,
	contract,
	region,
	submitting,
	onClose,
	onSave,
}: ContractDialogProps) {
	const { data: regions } = useHolidayRegions();
	const [term, setTerm] = useState(() => termFormDefaults());
	const [frame, setFrame] = useState<ContractFrameValues>(() => ({
		...contractFrameDefaults(contract),
		...(contract ? {} : region),
	}));
	const [cleared, setCleared] = useState<string[]>([]);
	const [regionChecked, setRegionChecked] = useState(false);
	const [errors, setErrors] = useState(NO_ERRORS);

	// As in the project form: a date marked as not given must not come into force
	// in another region unseen, so Save waits for the notice's check.
	const changesMarkedRegion =
		contract !== undefined &&
		contract.holidaysNotGiven.length > 0 &&
		(frame.holidayCountry !== (contract.holidayCountry ?? "") ||
			frame.holidaySubdivision !== (contract.holidaySubdivision ?? ""));

	const submit = () => {
		const next: ContractFieldErrors = {
			term: contract ? {} : validateTerm(term),
			frame: validateContractFrame(
				frame,
				contract ? contract.terms[0]?.effectiveFrom : term.effectiveFrom,
			),
			general: [],
		};
		setErrors(next);
		if (Object.keys(next.term).length > 0 || Object.keys(next.frame).length > 0) return;
		const written = contractFromForm(frame, contract?.terms ?? [termFromForm(term)], {
			companyHolidays: contract?.companyHolidays ?? [],
			holidaysNotGiven: (contract?.holidaysNotGiven ?? []).filter((day) => !cleared.includes(day)),
		});
		onSave(written, (err) => {
			const sorted = contractFieldErrors(apiFieldErrors(err), "contract", 0);
			const placed = Object.keys(sorted.term).length + Object.keys(sorted.frame).length;
			if (placed === 0 && sorted.general.length === 0) {
				sorted.general.push(describeError(err, "The contract could not be saved."));
			}
			setErrors(sorted);
		});
	};

	return (
		<Dialog open onClose={onClose} title={title}>
			<form
				onSubmit={(e) => {
					e.preventDefault();
					submit();
				}}
				className="space-y-4"
				noValidate
			>
				{!contract && (
					<ContractTermFields
						values={term}
						onChange={setTerm}
						errors={errors.term}
						startsBalance
						autoFocusField="scheduleType"
					/>
				)}
				<ContractFrameFields
					values={frame}
					onChange={(change) => {
						setFrame((f) => ({ ...f, ...change }));
						if ("holidaySubdivision" in change) setCleared([]);
					}}
					errors={errors.frame}
					holidayRegions={regions}
					withEnd={contract !== undefined}
					regionNotice={
						contract &&
						changesMarkedRegion && (
							<RevivedNotGivenNotice
								contract={contract}
								country={frame.holidayCountry}
								subdivision={frame.holidaySubdivision}
								regionName={regionName(frame, regions)}
								cleared={cleared.length > 0}
								onClear={setCleared}
								onChecked={setRegionChecked}
							/>
						)
					}
				/>
				{errors.general.length > 0 && (
					<div className="text-sm text-destructive-ink space-y-0.5" role="alert">
						{errors.general.map((message) => (
							<p key={message}>{message}</p>
						))}
					</div>
				)}
				<div className="flex gap-2 pt-1">
					<Button
						type="submit"
						disabled={submitting || (changesMarkedRegion && !regionChecked)}
						className="flex-1"
					>
						{submitting ? "Saving…" : "Save contract"}
					</Button>
					<Button type="button" variant="outline" onClick={onClose}>
						Cancel
					</Button>
				</div>
			</form>
		</Dialog>
	);
}
