/**
 * QuickLog — the button that opens the form for a past session. It opens by itself only for
 * the command palette's "Log a past session", which goes to the home page and says so in the
 * router's state.
 */

import { useIsFetching } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { asksToLog, takeFocus } from "@/shared/lib";
import { LogSessionForm } from "./LogSessionForm";

const SETTLED_MS = 300;

export function QuickLog({ label = "Quick log" }: { label?: string }) {
	const [open, setOpen] = useState(false);
	// Set once the form has closed: its button then takes the focus the form had.
	const closed = useRef(false);

	// Set while the page the form was opened on is still filling.
	const settling = useRef(false);

	const { pathname, search, hash, state } = useLocation();
	const navigate = useNavigate();
	const asked = asksToLog(state);
	useEffect(() => {
		if (!asked) return;
		setOpen(true);
		settling.current = true;
		// Said once: a reload or Back must not open it again.
		navigate({ pathname, search, hash }, { replace: true, state: null });
	}, [asked, navigate, pathname, search, hash]);

	// Opened so, the form is on a page whose panels above it are still being read, and they
	// push it down as they fill. Once they are there it is brought back into view, if the
	// person is still in it.
	const form = useRef<HTMLDivElement>(null);
	const reading = useIsFetching() > 0;
	useEffect(() => {
		if (!open || reading || !settling.current) return;
		// One answer may ask for the next, so the page has settled after a moment without a read.
		const settled = setTimeout(() => {
			settling.current = false;
			if (form.current?.contains(document.activeElement)) {
				form.current.scrollIntoView({ block: "nearest" });
			}
		}, SETTLED_MS);
		return () => clearTimeout(settled);
	}, [open, reading]);

	// Whoever scrolls while it fills has gone to look at something else.
	useEffect(() => {
		if (!open) return;
		const leave = () => {
			settling.current = false;
		};
		window.addEventListener("wheel", leave, { passive: true });
		window.addEventListener("touchmove", leave, { passive: true });
		return () => {
			window.removeEventListener("wheel", leave);
			window.removeEventListener("touchmove", leave);
		};
	}, [open]);

	if (open) {
		return (
			<div ref={form} className="scroll-my-4">
				<LogSessionForm
					onClose={() => {
						closed.current = true;
						setOpen(false);
					}}
				/>
			</div>
		);
	}
	return (
		<button
			type="button"
			ref={closed.current ? takeFocus : undefined}
			onClick={() => setOpen(true)}
			// On the sky: the header's chip, the panel with ink on it.
			className="inline-flex items-center gap-1.5 rounded-full bg-sidebar px-3 py-1 text-xs font-bold text-foreground shadow-soft hover:bg-card transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
			title="Log a past session"
		>
			<Plus className="w-3.5 h-3.5" />
			{label}
		</button>
	);
}
