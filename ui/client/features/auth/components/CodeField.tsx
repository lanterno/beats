import { useId, useState } from "react";
import { LINKISH_QUIET } from "./styles";

interface CodeFieldProps {
	label: string;
	value: string;
	onChange: (value: string) => void;
	/** Letters too, and nothing for the phone to fill in. */
	letters?: boolean;
}

/** A code, typed in or pasted as it was written. */
export function CodeField({ label, value, onChange, letters = false }: CodeFieldProps) {
	const id = useId();
	return (
		<div>
			<label
				htmlFor={id}
				className="block font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground mb-[5px]"
			>
				{label}
			</label>
			<input
				id={id}
				type="text"
				inputMode={letters ? "text" : "numeric"}
				autoComplete={letters ? "off" : "one-time-code"}
				autoCapitalize={letters ? "characters" : undefined}
				spellCheck={false}
				required
				value={value}
				onChange={(e) => onChange(e.target.value)}
				className={`w-full rounded-xl bg-secondary py-2.5 px-3 font-mono text-center text-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent ${letters ? "text-base tracking-[0.08em]" : "text-xl tracking-[0.2em]"}`}
				autoFocus
			/>
		</div>
	);
}

/** A code from the authenticator app, or a recovery code in its place. */
export function AppCodeField({ value, onChange }: Pick<CodeFieldProps, "value" | "onChange">) {
	const [recovery, setRecovery] = useState(false);
	return (
		<div className="space-y-2">
			<CodeField
				// Another field, so that a phone puts up the other keyboard.
				key={recovery ? "recovery" : "app"}
				label={recovery ? "Recovery code" : "Code from your app"}
				letters={recovery}
				value={value}
				onChange={onChange}
			/>
			<button
				type="button"
				className={LINKISH_QUIET}
				onClick={() => {
					setRecovery(!recovery);
					onChange("");
				}}
			>
				{recovery ? "Use a code from your app" : "Use a recovery code"}
			</button>
		</div>
	);
}
