/**
 * What the daemon sent, and the button that takes all of it back. It lists the
 * rows the Insights page draws, so what it shows is what is stored.
 */
import { useQueryClient } from "@tanstack/react-query";
import { Eye } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { sessionKeys, useFlowWindowsLastDay } from "@/entities/session";
import { del, describeError, type FlowWindow, type Schemas } from "@/shared/api";
import { ASSISTANT_NAME } from "@/shared/config";
import { aggregateFlowBy, downloadFile, shortBundleLabel } from "@/shared/lib";
import { Button, Panel, useConfirm } from "@/shared/ui";
import { DANGER_HOVER, HEADING, HEADING_ICON, LABEL, LEAD, LINKISH } from "./styles";

type Deleted = Schemas["DeleteSignalsResponse"];

/** Apps named on a row of their own; the rest are counted together. */
const APPS_SHOWN = 6;

const some = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;

/** What went, by the API's own count; null when the readings are not in it. The
 * web app and the API are deployed apart, and an older API has no such count. */
export function whatWent(gone: Partial<Deleted>): string | null {
	if (gone.deleted_windows === undefined) return null;
	const readings = gone.deleted_windows + (gone.deleted_summaries ?? 0);
	const offers = gone.deleted_suggestions ?? 0;
	const parts = [
		readings > 0 && some(readings, "reading"),
		offers > 0 && some(offers, "timer offer"),
	].filter(Boolean);
	return parts.length > 0 ? `Deleted ${parts.join(" and ")}` : "There was nothing to delete";
}

function Sent({ readings }: { readings: FlowWindow[] }) {
	if (readings.length === 0) {
		return (
			<p className="text-[12.5px] text-muted-foreground">
				Nothing from the daemon is stored for the last 24 hours.
			</p>
		);
	}
	const apps = aggregateFlowBy(readings, (w) => w.dominant_bundle_id, Number.POSITIVE_INFINITY);
	const others = apps.slice(APPS_SHOWN);
	const folders = aggregateFlowBy(readings, (w) => w.editor_repo, Number.POSITIVE_INFINITY);
	return (
		<div className="space-y-3">
			<p className={LABEL}>Last 24 hours</p>
			<ul className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
				{apps.slice(0, APPS_SHOWN).map(({ key, count }) => (
					<li key={key} className="flex items-center justify-between gap-2 text-[12.5px]">
						<span className="text-foreground font-medium">{shortBundleLabel(key)}</span>
						<span className="text-muted-foreground font-mono font-medium">{count}</span>
					</li>
				))}
				{others.length > 0 && (
					<li className="flex items-center justify-between gap-2 text-[12.5px]">
						<span className="text-foreground font-medium">{some(others.length, "more app")}</span>
						<span className="text-muted-foreground font-mono font-medium">
							{others.reduce((sum, { count }) => sum + count, 0)}
						</span>
					</li>
				)}
			</ul>
			<p className="text-[11px] font-medium text-muted-foreground break-words">
				{some(readings.length, "reading")} in all, about one a minute.
				{folders.length > 0 &&
					` Folders open in your editor: ${folders.map(({ key }) => key).join(", ")}.`}
			</p>
		</div>
	);
}

export function DaemonPrivacySection() {
	const { data: readings, isError, refetch } = useFlowWindowsLastDay();
	const cache = useQueryClient();
	const { confirm, confirmDialog } = useConfirm();
	const [deleting, setDeleting] = useState(false);

	const handleDeleteAll = async () => {
		const ok = await confirm({
			title: "Delete all signals?",
			detail: `This deletes all the daemon's readings, not only the last 24 hours, and can't be undone. Two things stay: the folder names and languages your sessions carry as tags, and what ${ASSISTANT_NAME} wrote from the readings, until you delete his data on his page. A daemon that is still paired goes on sending; revoke it above to stop it.`,
			confirmLabel: "Delete everything",
			tone: "danger",
		});
		if (!ok) return;
		setDeleting(true);
		try {
			const said = whatWent(await del<Partial<Deleted>>("/api/signals/all"));
			if (said) toast.success(said);
			else
				toast.error(
					"Your readings are still there: the server is being updated. Try again in a few minutes.",
				);
		} catch (error) {
			toast.error(describeError(error, "Failed to delete signals"));
		} finally {
			setDeleting(false);
			// The Insights page and the home page draw the same rows. After a failure
			// too: the answer may be what was lost, and not the delete.
			cache.invalidateQueries({ queryKey: sessionKeys.all });
		}
	};

	const handleExport = async () => {
		const end = new Date();
		const start = new Date(end.getTime() - 24 * 60 * 60 * 1000);
		const range = { start: start.toISOString(), end: end.toISOString() };
		try {
			await downloadFile(
				`/api/signals/flow-windows?${new URLSearchParams(range)}`,
				`beats-signals-${range.end.slice(0, 10)}.json`,
			);
		} catch {
			toast.error("Failed to export signals");
		}
	};

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<Eye className={HEADING_ICON} />
				What the daemon sends
			</h2>
			<Panel padding="p-5" className="space-y-4">
				<p className={LEAD}>
					When you pair it, your computer's name. Then once a minute: which app was in front and its
					category, how much of the minute was idle, how often you switched apps, your scores and,
					while a timer runs, its project. With the editor extension also the open folder's full
					path, the git branch and the language. While a timer runs, also which music, video, chat
					or social app stayed in front, and for how long. Never a window's title, what you type or
					what is on your screen.
				</p>

				{readings ? (
					<Sent readings={readings} />
				) : (
					isError && (
						<p className="text-[12.5px] text-muted-foreground">
							What it sent can't be read right now.{" "}
							<button type="button" className={LINKISH} onClick={() => refetch()}>
								Try again
							</button>
						</p>
					)
				)}

				<div className="flex flex-wrap gap-2 pt-4 border-t border-border">
					<Button variant="secondary" size="sm" onClick={handleExport} disabled={!readings?.length}>
						Export 24h (JSON)
					</Button>
					<Button
						variant="secondary"
						size="sm"
						onClick={handleDeleteAll}
						disabled={deleting}
						className={DANGER_HOVER}
					>
						{deleting ? "Deleting..." : "Delete all signals"}
					</Button>
				</div>
			</Panel>
			{confirmDialog}
		</section>
	);
}
