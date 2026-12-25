/** ‹ 2026 › — the year a dialog shows, one step either way. */

import { ChevronLeft, ChevronRight } from "lucide-react";

const STEP =
	"grid place-items-center w-7 h-7 rounded-full bg-secondary text-foreground hover:bg-sidebar-accent transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-40";

export interface YearStepperProps {
	year: number;
	onChange: (year: number) => void;
	disabled?: boolean;
}

export function YearStepper({ year, onChange, disabled }: YearStepperProps) {
	return (
		<div className="flex items-center justify-center gap-3">
			<button
				type="button"
				onClick={() => onChange(year - 1)}
				disabled={disabled}
				aria-label="Previous year"
				className={STEP}
			>
				<ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
			</button>
			<span className="font-heading text-[15px] font-extrabold" aria-live="polite">
				{year}
			</span>
			<button
				type="button"
				onClick={() => onChange(year + 1)}
				disabled={disabled}
				aria-label="Next year"
				className={STEP}
			>
				<ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
			</button>
		</div>
	);
}
