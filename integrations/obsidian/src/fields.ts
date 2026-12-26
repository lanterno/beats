/** Fields that say what they are, and what is wrong with what was put in them. */
import type { Setting } from "obsidian";

/** Obsidian draws a setting's name beside its controls and ties the two to nothing. */
export function nameControls(setting: Setting, name: string) {
	for (const control of setting.controlEl.querySelectorAll("input, select, .checkbox-container")) {
		if (!control.hasAttribute("aria-label")) control.setAttribute("aria-label", name);
	}
	return setting;
}

interface Field<T> {
	type: "date" | "number";
	/** Read out for the field, where the setting's name does not say it. */
	label: string;
	value: string;
	/** What was put in, or undefined when it cannot be. */
	read: (text: string) => T | undefined;
	/** Said beside the field then. */
	wrong: string;
	take: (value: T) => void;
	min?: string;
}

/** A field that is read once it is left: on the way there, "2026" is the year 2. */
export function addField<T>(setting: Setting, field: Field<T>) {
	return setting.addText((text) => {
		const { inputEl } = text;
		inputEl.type = field.type;
		inputEl.setAttribute("aria-label", field.label);
		if (field.min) inputEl.min = field.min;
		if (field.type === "number") {
			inputEl.step = "any";
			inputEl.addClass("work-hours-number");
		}
		text.setValue(field.value);
		const alert = setting.infoEl.createDiv({ cls: "work-hours-wrong", attr: { role: "alert" } });
		inputEl.addEventListener("change", () => {
			const found = inputEl.validity.badInput ? undefined : field.read(inputEl.value.trim());
			markField(inputEl, found === undefined);
			alert.setText(found === undefined ? field.wrong : "");
			if (found !== undefined) field.take(found);
		});
	});
}

export function markField(input: HTMLInputElement, wrong: boolean) {
	if (wrong) input.setAttribute("aria-invalid", "true");
	else input.removeAttribute("aria-invalid");
}

/** Goes to the first field that was refused, and says whether there is one. */
export function goToWrong(el: HTMLElement): boolean {
	const wrong = el.querySelector<HTMLInputElement>('[aria-invalid="true"]');
	wrong?.focus();
	return wrong !== null;
}
