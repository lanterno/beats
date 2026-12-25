/**
 * CompanyDayRow — one company holiday as a date and a name, with what is wrong
 * with it or worth knowing under it: a row of the Holidays dialog, and of the
 * list an organisation gives everybody on a project.
 */

import { Trash2 } from "lucide-react";
import type { ReactNode } from "react";
import { useId } from "react";
import { cn } from "@/shared/lib";
import type { CompanyHoliday } from "../model";

const FIELD =
	"w-full min-w-0 bg-secondary border-0 rounded-xl text-foreground px-3 py-2 text-[13px] font-medium focus:outline-hidden focus:ring-[3px] focus:ring-accent";
const REMOVE =
	"grid place-items-center w-7 h-7 shrink-0 rounded-full text-muted-foreground hover:bg-sidebar-accent hover:text-destructive transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-40";

export interface CompanyDayRowProps {
	/** Its place in the list, from 1, which its inputs are named by. */
	position: number;
	day: CompanyHoliday;
	errors?: Partial<Record<"date" | "name", string>>;
	/** Said under a row with nothing wrong with its date. */
	note?: string | null;
	disabled: boolean;
	onChange: (patch: Partial<CompanyHoliday>) => void;
	onRemove: () => void;
	children?: ReactNode;
}

export function CompanyDayRow({
	position,
	day,
	errors = {},
	note,
	disabled,
	onChange,
	onRemove,
	children,
}: CompanyDayRowProps) {
	const errorId = useId();
	const described = errors.date || errors.name || note ? errorId : undefined;
	return (
		<li className="border-t border-border py-2 text-[12.5px]">
			<div className="flex items-start gap-2">
				<input
					type="date"
					value={day.date}
					onChange={(e) => onChange({ date: e.target.value })}
					aria-label={`Company holiday ${position}: date`}
					aria-invalid={errors.date ? true : undefined}
					aria-describedby={described}
					className={cn(FIELD, "font-mono font-bold w-[9.5rem] flex-none")}
				/>
				<input
					type="text"
					value={day.name}
					maxLength={80}
					onChange={(e) => onChange({ name: e.target.value })}
					placeholder="e.g. Christmas Eve"
					aria-label={`Company holiday ${position}: name`}
					aria-invalid={errors.name ? true : undefined}
					aria-describedby={described}
					className={FIELD}
				/>
				<button
					type="button"
					onClick={onRemove}
					disabled={disabled}
					aria-label={`Remove company holiday ${position}`}
					className={REMOVE}
				>
					<Trash2 className="w-[13px] h-[13px]" aria-hidden="true" />
				</button>
			</div>
			{described && (
				<p
					id={errorId}
					className={cn(
						"mt-1 text-xs",
						errors.date || errors.name ? "text-destructive-ink" : "text-muted-foreground",
					)}
				>
					{[errors.date, errors.name, note].filter(Boolean).join(" · ")}
				</p>
			)}
			{children}
		</li>
	);
}
