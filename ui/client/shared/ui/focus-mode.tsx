/**
 * Focus Mode Component
 * Distraction-free overlay: large timer, project name, stop button.
 * Toggled via F key or button. Supports fullscreen.
 */

import { Maximize2, Minimize2, Square } from "lucide-react";
import { useCallback, useEffect } from "react";
import { cn } from "@/shared/lib/cn";
import { formatSecondsToTime } from "@/shared/lib/format";
import { AnimatedDigits } from "./animated-digits";

interface FocusModeProps {
	open: boolean;
	onClose: () => void;
	isRunning: boolean;
	totalSeconds: number;
	projectName: string | undefined;
	projectColor: string | undefined;
	onStop: () => void;
}

export function FocusMode({
	open,
	onClose,
	isRunning,
	totalSeconds,
	projectName,
	projectColor,
	onStop,
}: FocusModeProps) {
	const toggleFullscreen = useCallback(() => {
		if (document.fullscreenElement) {
			document.exitFullscreen();
		} else {
			document.documentElement.requestFullscreen();
		}
	}, []);

	// Close on Escape or F
	useEffect(() => {
		if (!open) return;
		function handleKey(e: KeyboardEvent) {
			// Ctrl+F and the like stay the browser's.
			const plain = !e.ctrlKey && !e.metaKey && !e.altKey;
			if (e.key === "Escape" || (plain && (e.key === "f" || e.key === "F"))) {
				e.preventDefault();
				onClose();
				if (document.fullscreenElement) {
					document.exitFullscreen();
				}
			}
		}
		window.addEventListener("keydown", handleKey);
		return () => window.removeEventListener("keydown", handleKey);
	}, [open, onClose]);

	// Exit focus mode if timer stops
	useEffect(() => {
		if (open && !isRunning) {
			onClose();
			if (document.fullscreenElement) {
				document.exitFullscreen();
			}
		}
	}, [open, isRunning, onClose]);

	if (!open) return null;

	return (
		// The haze over the sky, blurred: the hills still show through under
		// the figure. The digits are ink, as the mockup's running timer.
		<div className="fixed inset-0 z-[200] bg-background/85 backdrop-blur-xl flex flex-col items-center justify-center">
			{/* Top controls */}
			<div className="absolute top-4 right-4 flex items-center gap-2">
				<button
					type="button"
					onClick={toggleFullscreen}
					className="p-2 rounded-full text-muted-foreground/60 hover:text-muted-foreground transition-colors"
					title="Toggle fullscreen"
				>
					{document.fullscreenElement ? (
						<Minimize2 className="w-5 h-5" />
					) : (
						<Maximize2 className="w-5 h-5" />
					)}
				</button>
				<button
					type="button"
					onClick={onClose}
					className="px-3 py-1.5 rounded-full text-xs font-bold text-muted-foreground hover:text-foreground transition-colors"
				>
					ESC
				</button>
			</div>

			{/* Project indicator */}
			{projectName && (
				<div className="flex items-center gap-3 mb-6">
					<div className="w-3 h-3 rounded-full" style={{ backgroundColor: projectColor }} />
					<span className="text-muted-foreground text-lg font-medium">{projectName}</span>
				</div>
			)}

			{/* Giant timer */}
			<AnimatedDigits
				value={formatSecondsToTime(totalSeconds)}
				className={cn(
					"font-heading font-extrabold tracking-tight text-foreground",
					"text-7xl sm:text-8xl md:text-9xl",
				)}
			/>

			{/* Pulse indicator */}
			<div className="mt-6 flex items-center gap-2">
				<span className="w-2 h-2 rounded-full bg-accent animate-pulse" />
				<span className="text-muted-foreground text-sm">Recording</span>
			</div>

			{/* Stop button */}
			<button
				type="button"
				onClick={onStop}
				className="mt-12 flex items-center gap-2.5 px-8 py-3 rounded-full text-sm font-bold bg-destructive-ink text-destructive-foreground hover:bg-destructive-ink/85 transition-colors"
			>
				<Square className="w-4 h-4" />
				Stop
			</button>

			{/* Keyboard hint */}
			<p className="absolute bottom-6 text-muted-foreground text-xs">
				Press{" "}
				<kbd className="px-2 py-0.5 rounded-full bg-secondary/30 text-muted-foreground">F</kbd> or{" "}
				<kbd className="px-2 py-0.5 rounded-full bg-secondary/30 text-muted-foreground">ESC</kbd> to
				exit
			</p>
		</div>
	);
}
