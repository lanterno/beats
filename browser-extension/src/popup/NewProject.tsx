import { type FormEvent, useState } from "react";
import { NAME_LENGTH } from "../tracker/local.ts";
import { Icon } from "../ui/icons.tsx";
import type { Act } from "./Popup.tsx";

interface Props {
	act: Act;
	busy: boolean;
	/** Start the timer on it too, which the button then says. */
	start: boolean;
	autoFocus?: boolean;
	onDone?: () => void;
}

export function NewProject({ act, busy, start, autoFocus, onDone }: Props) {
	const [name, setName] = useState("");

	const submit = async (event: FormEvent) => {
		event.preventDefault();
		if (await act({ type: "add-project", name, start })) {
			setName("");
			onDone?.();
		}
	};

	return (
		<form className="new-project" onSubmit={submit}>
			<input
				className="field"
				aria-label="Project name"
				placeholder="Project name"
				maxLength={NAME_LENGTH}
				value={name}
				onChange={(e) => setName(e.target.value)}
				// biome-ignore lint/a11y/noAutofocus: opened to type this one field.
				autoFocus={autoFocus}
			/>
			<button type="submit" className="btn primary" disabled={busy || !name.trim()}>
				<Icon name={start ? "play" : "plus"} /> {start ? "Start" : "Add"}
			</button>
		</form>
	);
}
