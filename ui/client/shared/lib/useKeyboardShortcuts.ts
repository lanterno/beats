/**
 * Keyboard Shortcuts Hook
 * Handles global keyboard shortcuts for navigation. None starts or stops the
 * timer: a key pressed by accident would write or end recorded hours.
 */
import { useEffect } from "react";

interface ShortcutActions {
	selectProject: (index: number) => void;
	openCommandPalette: () => void;
	toggleFocusMode: () => void;
}

function isInputFocused(): boolean {
	const el = document.activeElement;
	if (!el) return false;
	const tag = el.tagName.toLowerCase();
	return (
		tag === "input" ||
		tag === "textarea" ||
		tag === "select" ||
		(el as HTMLElement).isContentEditable
	);
}

export function useKeyboardShortcuts(actions: ShortcutActions) {
	useEffect(() => {
		function handleKeyDown(e: KeyboardEvent) {
			// Cmd+K or Ctrl+K — command palette
			if ((e.metaKey || e.ctrlKey) && e.key === "k") {
				e.preventDefault();
				actions.openCommandPalette();
				return;
			}

			// Skip shortcuts when typing in inputs
			if (isInputFocused()) return;

			// With one of these the key is the browser's, such as Ctrl+F to find. Shift is
			// not among them: "/" is Shift+7 on a German keyboard.
			if (e.ctrlKey || e.metaKey || e.altKey) return;

			// "/" — command palette (not in input)
			if (e.key === "/") {
				e.preventDefault();
				actions.openCommandPalette();
				return;
			}

			// F — toggle focus mode
			if (e.key === "f" || e.key === "F") {
				e.preventDefault();
				actions.toggleFocusMode();
				return;
			}

			// 1-9 — select project by index
			const num = parseInt(e.key, 10);
			if (num >= 1 && num <= 9) {
				e.preventDefault();
				actions.selectProject(num - 1);
				return;
			}
		}

		window.addEventListener("keydown", handleKeyDown);
		return () => window.removeEventListener("keydown", handleKeyDown);
	}, [actions]);
}
