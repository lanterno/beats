/**
 * A box that scrolls sideways what does not fit in it, by the keyboard too:
 * while it holds more than it shows it can be focused, and says what it is.
 * One that holds everything is no stop on the way through the page.
 */

import { type ReactNode, useEffect, useRef, useState } from "react";
import { cn } from "@/shared/lib/cn";

export interface ScrollerProps {
	/** What it holds, for a reader who lands on it: "Hours a day in 2026". */
	label: string;
	className?: string;
	children: ReactNode;
}

export function Scroller({ label, className, children }: ScrollerProps) {
	const box = useRef<HTMLDivElement>(null);
	const [scrolls, setScrolls] = useState(false);
	useEffect(() => {
		const el = box.current;
		// jsdom has no layout, and so nothing to watch.
		if (!el || typeof ResizeObserver === "undefined") return;
		// Called once for each as it starts to watch: the box, and what is in it.
		const watch = new ResizeObserver(() => setScrolls(el.scrollWidth > el.clientWidth + 1));
		watch.observe(el);
		if (el.firstElementChild) watch.observe(el.firstElementChild);
		return () => watch.disconnect();
	}, []);
	const reached = scrolls ? { tabIndex: 0, role: "group", "aria-label": label } : {};
	return (
		<div
			ref={box}
			className={cn(
				"overflow-x-auto rounded-md focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
				className,
			)}
			{...reached}
		>
			{children}
		</div>
	);
}
