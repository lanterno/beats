/**
 * LogSessionForm — a past session by hand: project, start and end. No note and no tags: the
 * tags come from the daemon's flow signals. The rules of the two times are `logTimes.ts`.
 */

import { useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { useId, useRef, useState } from "react";
import { toast } from "sonner";
import { ProjectPicker, projectKeys, useProjects, visibleProjects } from "@/entities/project";
import { sessionKeys } from "@/entities/session";
import { billingRootKey, describeError, organisationsRootKey, post } from "@/shared/api";
import { cn, formatDuration, takeFocus, useNow } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { minutesOf, openingTimes, overMidnight, readTimes, withEnd, withStart } from "./logTimes";

const LABEL = "font-body text-[10px] font-bold uppercase tracking-[0.14em] text-muted-foreground";

// The mockup's `.dlg input`: no border, the figures face, and the ground that shows on its own.
const FIELD =
	"w-full rounded-xl px-2.5 py-1.5 text-xs font-mono font-bold text-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent";

export interface LogSessionFormProps {
	/** The project it is on, where the page has one; else it is picked here. */
	projectId?: string;
	/** The local day it was opened for ('YYYY-MM-DD'). */
	day?: string;
	/** Inside a panel already: on the wash, with its fields on the panel's colour. */
	inPanel?: boolean;
	onClose: () => void;
	onSaved?: () => void;
}

export function LogSessionForm({ projectId, day, inPanel, onClose, onSaved }: LogSessionFormProps) {
	const fieldId = useId();
	const startRef = useRef<HTMLInputElement>(null);
	const endRef = useRef<HTMLInputElement>(null);
	const { data: projects } = useProjects();
	const queryClient = useQueryClient();
	const activeProjects = visibleProjects(projects);

	const [picked, setPicked] = useState<string | null>(null);
	const [times, setTimes] = useState(() => openingTimes(day, new Date()));
	const [saving, setSaving] = useState(false);

	const only = activeProjects.length === 1 ? activeProjects[0].id : null;
	const target = projectId ?? picked ?? only;

	const now = useNow();
	const state = readTimes(times, now);
	const night = overMidnight(times, new Date(now));
	const canSave = state === "fine" || state === "end-to-come";

	const handleSave = async () => {
		if (!target || !canSave) return;
		setSaving(true);
		try {
			await post("/api/beats/", {
				project_id: target,
				start: new Date(times.start).toISOString(),
				end: new Date(times.end).toISOString(),
			});
			queryClient.invalidateQueries({ queryKey: sessionKeys.all });
			// A beat moves the project's week, its ledger and its balance too.
			queryClient.invalidateQueries({ queryKey: projectKeys.all });
			// And, on a billed project, the month's billing.
			queryClient.invalidateQueries({ queryKey: billingRootKey });
			// And, on an organisation's project, what the organisation reads.
			queryClient.invalidateQueries({ queryKey: organisationsRootKey });
			toast("Session logged");
			onSaved?.();
			onClose();
		} catch (err) {
			toast.error(describeError(err, "Failed to log session"));
		} finally {
			setSaving(false);
		}
	};

	const field = cn(FIELD, inPanel ? "bg-card" : "bg-secondary");
	const refusal =
		state === "backwards"
			? "End time must be after the start time."
			: state === "start-to-come"
				? "The start is still to come. Choose a time that has passed."
				: null;

	const form = (
		// biome-ignore lint/a11y/useSemanticElements: a <fieldset>'s name is a <legend>, and its min-inline-size breaks the grid
		<div
			role="group"
			aria-label="Log a session"
			ref={takeFocus}
			tabIndex={-1}
			className="space-y-2.5 focus:outline-hidden"
		>
			<div className="flex items-center justify-between">
				<span className={LABEL}>Log a session</span>
				<button
					type="button"
					onClick={onClose}
					aria-label="Close"
					className="grid place-items-center w-6 h-6 -my-1 rounded-full text-muted-foreground hover:bg-sidebar-accent hover:text-foreground transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
				>
					<X className="w-3 h-3" />
				</button>
			</div>

			{!projectId && (
				<ProjectPicker
					projects={activeProjects}
					value={target}
					onChange={setPicked}
					compact
					ariaLabel="Project"
				/>
			)}

			<div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
				<div>
					<label htmlFor={`${fieldId}-start`} className={`${LABEL} block mb-1`}>
						Start
					</label>
					<input
						ref={startRef}
						id={`${fieldId}-start`}
						type="datetime-local"
						value={times.start}
						onChange={(e) => {
							const { value } = e.target;
							setTimes((before) => withStart(before, value));
						}}
						className={field}
					/>
				</div>
				<div>
					<label htmlFor={`${fieldId}-end`} className={`${LABEL} block mb-1`}>
						End
					</label>
					<input
						ref={endRef}
						id={`${fieldId}-end`}
						type="datetime-local"
						value={times.end}
						onChange={(e) => {
							const { value } = e.target;
							setTimes((before) => withEnd(before, value));
						}}
						className={field}
					/>
				</div>
			</div>

			{refusal && (
				<p className="text-xs font-medium text-destructive-ink" role="alert">
					{refusal}
				</p>
			)}
			{night && (
				<Button
					type="button"
					variant="secondary"
					size="sm"
					onClick={() => {
						setTimes(night.times);
						// The button goes with the fault it mends.
						(night.field === "Start" ? startRef : endRef).current?.focus();
					}}
					className="h-auto min-h-9 max-w-full whitespace-normal py-1.5"
				>
					Over midnight? {night.field} on {night.at}
				</Button>
			)}
			{canSave && (
				<p className="text-xs font-medium text-muted-foreground">
					Duration{" "}
					<span className="font-mono font-bold text-foreground">
						{formatDuration(minutesOf(times))}
					</span>
				</p>
			)}
			{state === "end-to-come" && (
				<p className="text-xs font-medium text-muted-foreground">
					The end is still to come. The hours count already.
				</p>
			)}

			<Button
				type="button"
				size="sm"
				onClick={handleSave}
				disabled={!target || !canSave || saving}
				className="w-full"
			>
				<Check className="w-3 h-3" />
				Log Session
			</Button>
		</div>
	);
	const arrives = { animation: "fadeSlideIn 150ms ease-out both" };
	return inPanel ? (
		<div className="rounded-[1.125rem] bg-secondary p-4" style={arrives}>
			{form}
		</div>
	) : (
		<Panel padding="px-5 py-4" style={arrives}>
			{form}
		</Panel>
	);
}
