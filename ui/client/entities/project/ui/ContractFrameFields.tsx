/**
 * ContractFrameFields — the contract around its terms: the holiday region, the
 * opening balance, the end and the vacation entitlement. Shared by the project
 * form and by the dialog in which an organisation writes a contract it manages,
 * so both hold the pen on the same fields.
 */

import type { ReactNode } from "react";
import { APP_NAME } from "@/shared/config";
import {
	type ContractFrameErrors,
	type ContractFrameValues,
	type HolidayRegion,
	MAX_BALANCE_HOURS,
} from "../model";
import { VacationFields } from "./VacationFields";

export interface ContractFrameFieldsProps {
	values: ContractFrameValues;
	/** What changed. A change of region always names the subdivision too. */
	onChange: (change: Partial<ContractFrameValues>) => void;
	errors: ContractFrameErrors;
	/** Undefined until they are read. */
	holidayRegions: HolidayRegion[] | undefined;
	/** Whether to ask when it ended: not of a contract being set up. */
	withEnd: boolean;
	autoFocusRegion?: boolean;
	/** Said under the region. */
	regionNotice?: ReactNode;
}

const inputCls =
	"w-full rounded-xl bg-secondary py-2 px-3 text-base text-foreground placeholder:text-muted-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent aria-invalid:ring-2 aria-invalid:ring-destructive/60";
const labelCls =
	"block font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground mb-1.5";
const errorCls = "mt-1 text-xs text-destructive-ink";

/** The region a contract names, in words: its code until the list is read. */
export function regionName(
	{ holidayCountry, holidaySubdivision }: ContractFrameValues,
	regions: HolidayRegion[] | undefined,
): string {
	const region = regions?.find((r) => r.code === holidayCountry);
	if (!holidaySubdivision) return region?.name ?? holidayCountry;
	return (
		region?.subdivisions.find((sd) => sd.code === holidaySubdivision)?.name ?? holidaySubdivision
	);
}

export function ContractFrameFields({
	values,
	onChange,
	errors,
	holidayRegions,
	withEnd,
	autoFocusRegion,
	regionNotice,
}: ContractFrameFieldsProps) {
	const selectedRegion = holidayRegions?.find((r) => r.code === values.holidayCountry);
	// Until the list arrives, keep whatever code the contract already has
	// selectable so a re-render cannot blank it.
	const countryOptions: HolidayRegion[] =
		holidayRegions ??
		(values.holidayCountry
			? [{ code: values.holidayCountry, name: values.holidayCountry, subdivisions: [] }]
			: []);

	return (
		<>
			<div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
				<div>
					<label htmlFor="project-form-holiday-country" className={labelCls}>
						Holiday region
					</label>
					<select
						id="project-form-holiday-country"
						value={values.holidayCountry}
						onChange={(e) => onChange({ holidayCountry: e.target.value, holidaySubdivision: "" })}
						autoFocus={autoFocusRegion}
						aria-invalid={errors.holidayCountry ? true : undefined}
						aria-describedby={
							errors.holidayCountry ? "project-form-holiday-country-error" : undefined
						}
						className={inputCls}
					>
						<option value="">
							{holidayRegions ? "No region — holidays not counted" : "Loading regions…"}
						</option>
						{countryOptions.map((r) => (
							<option key={r.code} value={r.code}>
								{r.name}
							</option>
						))}
					</select>
					{errors.holidayCountry && (
						<p id="project-form-holiday-country-error" className={errorCls}>
							{errors.holidayCountry}
						</p>
					)}
				</div>
				{selectedRegion && selectedRegion.subdivisions.length > 0 && (
					<div>
						<label htmlFor="project-form-holiday-subdivision" className={labelCls}>
							Region within {selectedRegion.name}
						</label>
						<select
							id="project-form-holiday-subdivision"
							value={values.holidaySubdivision}
							onChange={(e) => onChange({ holidaySubdivision: e.target.value })}
							aria-invalid={errors.holidaySubdivision ? true : undefined}
							aria-describedby={
								errors.holidaySubdivision ? "project-form-holiday-subdivision-error" : undefined
							}
							className={inputCls}
						>
							<option value="">Whole country</option>
							{selectedRegion.subdivisions.map((sd) => (
								<option key={sd.code} value={sd.code}>
									{sd.name}
								</option>
							))}
						</select>
						{errors.holidaySubdivision && (
							<p id="project-form-holiday-subdivision-error" className={errorCls}>
								{errors.holidaySubdivision}
							</p>
						)}
					</div>
				)}
			</div>
			{regionNotice}

			<div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
				<div>
					<label htmlFor="project-form-opening-balance" className={labelCls}>
						Opening balance (hours)
					</label>
					<input
						id="project-form-opening-balance"
						type="number"
						step="0.25"
						min={-MAX_BALANCE_HOURS}
						max={MAX_BALANCE_HOURS}
						inputMode="decimal"
						value={values.openingBalanceHours}
						onChange={(e) => onChange({ openingBalanceHours: e.target.value })}
						placeholder="0"
						aria-invalid={errors.openingBalanceHours ? true : undefined}
						aria-describedby={
							errors.openingBalanceHours
								? "project-form-opening-balance-error"
								: "project-form-opening-balance-hint"
						}
						className={inputCls}
					/>
					{errors.openingBalanceHours ? (
						<p id="project-form-opening-balance-error" className={errorCls}>
							{errors.openingBalanceHours}
						</p>
					) : (
						<p
							id="project-form-opening-balance-hint"
							className="mt-1 text-[11px] text-muted-foreground/70"
						>
							Hours banked before {APP_NAME} started counting; negative if owed. For a payout or
							reset later, use Adjust balance.
						</p>
					)}
				</div>
				{withEnd && (
					<div>
						<label htmlFor="project-form-ended-on" className={labelCls}>
							Ended on (optional)
						</label>
						<input
							id="project-form-ended-on"
							type="date"
							value={values.endedOn}
							onChange={(e) => onChange({ endedOn: e.target.value })}
							aria-invalid={errors.endedOn ? true : undefined}
							aria-describedby={errors.endedOn ? "project-form-ended-on-error" : undefined}
							className={inputCls}
						/>
						{errors.endedOn && (
							<p id="project-form-ended-on-error" className={errorCls}>
								{errors.endedOn}
							</p>
						)}
					</div>
				)}
			</div>

			<VacationFields
				values={values}
				onChange={(field, value) => onChange({ [field]: value })}
				errors={errors}
				inputCls={inputCls}
				labelCls={labelCls}
				errorCls={errorCls}
			/>
		</>
	);
}
