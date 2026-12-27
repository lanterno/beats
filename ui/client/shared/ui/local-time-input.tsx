/**
 * LocalTimeInput: a moment, picked in local time. The input has no value while it is half
 * typed or names a day that is none ("Nov 31", on the way from Dec 31 to Nov 30). That is
 * held here as it is and reported as null: written back, the last time would land in the
 * middle of the typing. A time nobody has changed keeps its seconds, which the input leaves out.
 */

import { type ComponentProps, useState } from "react";
import { toLocalDatetimeLocalString } from "@/shared/lib/date";

export interface LocalTimeInputProps
	extends Omit<ComponentProps<"input">, "type" | "value" | "onChange"> {
	/** An ISO instant, read when the input mounts. */
	initial: string | null;
	/** The ISO instant typed, or null while there is none. */
	onChange: (time: string | null) => void;
}

export function LocalTimeInput({ initial, onChange, ...input }: LocalTimeInputProps) {
	const [typed, setTyped] = useState(() =>
		initial ? toLocalDatetimeLocalString(new Date(initial)) : "",
	);
	return (
		<input
			{...input}
			type="datetime-local"
			value={typed}
			onChange={(e) => {
				const { value } = e.target;
				setTyped(value);
				onChange(value ? new Date(value).toISOString() : null);
			}}
		/>
	);
}
