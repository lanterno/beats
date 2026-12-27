/**
 * Command Palette Component
 *
 * Presentational Cmd+K overlay. Callers pass the full list of available
 * commands via `items`; the palette handles fuzzy filtering, recency boosts,
 * keyboard navigation, and invocation. Each invocation is reported via
 * `onInvoke(item.id)` so the caller can record it in a recency store.
 */

import { Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { cn } from "@/shared/lib/cn";
import { fuzzyRank } from "@/shared/lib/fuzzyMatch";

export interface CommandItem {
	id: string;
	label: string;
	/** Optional secondary text shown on the right (e.g. shortcut or path). */
	sublabel?: string;
	/** Keywords included in match text beyond `label`. */
	keywords?: string[];
	icon?: React.ReactNode;
	/** Project-style colored dot rendered in place of `icon`. */
	color?: string;
	action: () => void;
}

interface CommandPaletteProps {
	open: boolean;
	onClose: () => void;
	items: CommandItem[];
	/** Called with the item id after its action runs; use for recency tracking. */
	onInvoke?: (id: string) => void;
	/** Optional per-item boost [0, 1] added to fuzzy score before sorting. */
	recencyBoost?: (id: string) => number;
}

export function CommandPalette({
	open,
	onClose,
	items,
	onInvoke,
	recencyBoost,
}: CommandPaletteProps) {
	const [query, setQuery] = useState("");
	const [selectedIndex, setSelectedIndex] = useState(0);
	const inputRef = useRef<HTMLInputElement>(null);

	const filtered = useMemo(() => {
		const matchText = (item: CommandItem) => [item.label, ...(item.keywords ?? [])].join(" ");
		const boost = recencyBoost ? (item: CommandItem) => recencyBoost(item.id) : undefined;
		return fuzzyRank(items, query, matchText, boost).map((r) => r.item);
	}, [items, query, recencyBoost]);

	// Emptied as it opens, since a command that ran closes it from outside.
	useEffect(() => {
		if (!open) return;
		setQuery("");
		setSelectedIndex(0);
		requestAnimationFrame(() => inputRef.current?.focus());
	}, [open]);

	useEffect(() => {
		if (!open) return;

		function handleKey(e: KeyboardEvent) {
			if (e.key === "Escape") {
				e.preventDefault();
				onClose();
			} else if (e.key === "ArrowDown") {
				e.preventDefault();
				setSelectedIndex((i) => Math.min(i + 1, filtered.length - 1));
			} else if (e.key === "ArrowUp") {
				e.preventDefault();
				setSelectedIndex((i) => Math.max(i - 1, 0));
			} else if (e.key === "Enter") {
				e.preventDefault();
				const item = filtered[selectedIndex];
				if (item) {
					item.action();
					onInvoke?.(item.id);
				}
			}
		}

		window.addEventListener("keydown", handleKey);
		return () => window.removeEventListener("keydown", handleKey);
	}, [open, onClose, filtered, selectedIndex, onInvoke]);

	if (!open) return null;

	return (
		<div className="fixed inset-0 z-[100] flex items-start justify-center pt-[20vh]">
			{/* Backdrop */}
			<button
				type="button"
				aria-label="Close command palette"
				className="absolute inset-0 bg-veil backdrop-blur-sm"
				onClick={onClose}
			/>

			{/* Palette */}
			<div
				className="relative w-full max-w-md rounded-[1.5rem] bg-card shadow-card overflow-hidden"
				style={{ animation: "fadeSlideIn 150ms ease-out both" }}
			>
				{/* Search input */}
				<div className="flex items-center gap-3 px-4 py-3 border-b border-border">
					<Search className="w-4 h-4 text-muted-foreground shrink-0" />
					<input
						ref={inputRef}
						value={query}
						onChange={(e) => {
							setQuery(e.target.value);
							// The first of the new results, whatever was marked in the list before.
							setSelectedIndex(0);
						}}
						placeholder="Search projects, actions..."
						className="flex-1 bg-transparent text-sm text-foreground placeholder:text-muted-foreground focus:outline-none"
					/>
					<kbd className="text-[10px] text-muted-foreground bg-secondary rounded-full px-2 py-0.5">
						ESC
					</kbd>
				</div>

				{/* Results */}
				<div className="max-h-72 overflow-y-auto py-1">
					{filtered.length === 0 ? (
						<div className="px-4 py-6 text-center text-muted-foreground text-xs">
							No results found
						</div>
					) : (
						filtered.map((item, i) => (
							<button
								type="button"
								key={item.id}
								onClick={() => {
									item.action();
									onInvoke?.(item.id);
								}}
								// A move, not an entry: results that change under a resting pointer would be marked.
								onMouseMove={() => setSelectedIndex(i)}
								className={cn(
									"w-full flex items-center gap-3 px-4 py-2 text-left transition-colors",
									i === selectedIndex ? "bg-secondary text-foreground" : "text-foreground",
								)}
							>
								{item.color ? (
									<div
										className="w-3 h-3 rounded-full shrink-0"
										style={{ backgroundColor: item.color }}
									/>
								) : (
									<span className="text-muted-foreground shrink-0">{item.icon}</span>
								)}
								<span className="text-sm truncate flex-1">{item.label}</span>
								{item.sublabel && (
									<kbd className="text-[10px] text-muted-foreground bg-secondary rounded-full px-2 py-0.5 shrink-0">
										{item.sublabel}
									</kbd>
								)}
							</button>
						))
					)}
				</div>
			</div>
		</div>
	);
}
