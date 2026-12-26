/**
 * Google Health: sleep, HRV and the resting heart rate (docs/body-data.md).
 *
 * What is read, what for and who gets it is said in a dialog of its own before
 * Google's page, as Google asks of whoever reads health data, and whether the
 * assistant may have the figures is a question by itself, unticked. Nothing is
 * drawn on a server without a Google client for it, unless one is connected.
 */

import { HeartPulse } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import {
	fetchGoogleHealthAuthUrl,
	useConnectGoogleHealth,
	useDisconnectGoogleHealth,
	useGoogleHealthStatus,
	useSetAssistantReads,
} from "@/entities/google-health";
import { describeError } from "@/shared/api";
import { APP_NAME, ASSISTANT_NAME } from "@/shared/config";
import { describeWhen, useOAuthCallback } from "@/shared/lib";
import { Button, Dialog, Panel } from "@/shared/ui";
import { CHIP, CONNECTED_DOT, DANGER_HOVER, HEADING, HEADING_ICON, LEAD } from "./styles";

const BODY = "text-[13px] leading-normal font-medium text-foreground";

export function GoogleHealthSection() {
	const { data: status } = useGoogleHealthStatus();
	const connect = useConnectGoogleHealth();
	const setAssistant = useSetAssistantReads();
	const disconnect = useDisconnectGoogleHealth();
	const [asking, setAsking] = useState<"connect" | "disconnect" | "delete" | null>(null);
	const [assistantReads, setAssistantReads] = useState(false);
	const [leaving, setLeaving] = useState(false);

	useOAuthCallback(
		"google-health",
		// The promise, since a callback of `mutate` is dropped once the tab is left.
		(callback, { onSuccess, onError }) =>
			void connect.mutateAsync(callback).then(onSuccess, onError),
		() => toast.success("Google Health connected"),
		(err) => toast.error(describeError(err, "Failed to connect Google Health")),
	);

	// Back from Google may show this page as it was left.
	useEffect(() => {
		const onShow = (event: PageTransitionEvent) => {
			if (event.persisted) setLeaving(false);
		};
		window.addEventListener("pageshow", onShow);
		return () => window.removeEventListener("pageshow", onShow);
	}, []);

	if (!status || !(status.available || status.connected || status.days_kept)) return null;

	const openConnect = () => {
		setAssistantReads(false);
		setAsking("connect");
	};

	const goToGoogle = async () => {
		setLeaving(true);
		try {
			window.location.href = await fetchGoogleHealthAuthUrl(assistantReads);
		} catch (err) {
			setLeaving(false);
			toast.error(describeError(err, "Google's page can't be opened right now"));
		}
	};

	const end = (figures: "keep" | "delete") =>
		disconnect.mutate(figures, {
			onSuccess: ({ revoked }) => {
				setAsking(null);
				if (!status.connected) {
					toast.success("The days from Google Health are deleted");
					return;
				}
				const done = figures === "delete" ? "disconnected, and its days deleted" : "disconnected";
				if (revoked) toast.success(`Google Health ${done}`);
				else
					toast.warning(`Google Health ${done}`, {
						description: `Google didn't confirm. You can also take ${APP_NAME}'s access away in your Google account, under third-party connections.`,
					});
			},
			onError: (err) => toast.error(describeError(err, "Failed to disconnect")),
		});

	const read = [status.sleep && "sleep", status.heart && "HRV and resting heart rate"]
		.filter(Boolean)
		.join(", ");

	const assistantBox = (checked: boolean, onChange: (next: boolean) => void, disabled = false) => (
		<label className="flex items-start gap-2 text-[12.5px] font-medium text-foreground">
			<input
				type="checkbox"
				checked={checked}
				disabled={disabled}
				onChange={(event) => onChange(event.target.checked)}
				className="mt-0.5 w-3.5 h-3.5 shrink-0 rounded accent-accent"
			/>
			<span>
				Let {ASSISTANT_NAME} use last night's figures in the brief and in chat. They are then sent
				to Anthropic, whose AI writes for {ASSISTANT_NAME}.
			</span>
		</label>
	);

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<HeartPulse className={HEADING_ICON} />
				Google Health
			</h2>
			<Panel padding="p-5" className="space-y-3">
				{!status.connected ? (
					<>
						<p className={LEAD}>
							See how you slept, your HRV and your resting heart rate beside your week, from a
							Fitbit, a Pixel Watch or whatever else writes to Google Health.
						</p>
						<div className="flex flex-wrap gap-3">
							{status.available && (
								<Button
									variant="secondary"
									size="sm"
									onClick={openConnect}
									disabled={connect.isPending}
								>
									{connect.isPending ? "Connecting…" : "Connect Google Health"}
								</Button>
							)}
							{status.days_kept && (
								<Button
									variant="secondary"
									size="sm"
									onClick={() => setAsking("delete")}
									className={DANGER_HOVER}
								>
									Delete the days kept
								</Button>
							)}
						</div>
					</>
				) : (
					<>
						<div className="flex flex-wrap items-center gap-3">
							{status.ended ? (
								<span className={CHIP}>Access ended</span>
							) : (
								<span className={CHIP}>
									<span className={CONNECTED_DOT} />
									Connected to Google Health
								</span>
							)}
							{status.ended && status.available && (
								<Button variant="secondary" size="sm" onClick={openConnect}>
									Connect again
								</Button>
							)}
							<Button
								variant="secondary"
								size="sm"
								onClick={() => setAsking("disconnect")}
								className={DANGER_HOVER}
							>
								Disconnect
							</Button>
						</div>
						<p className={LEAD}>
							{status.ended
								? "Google no longer lets the figures be read. Those read before are still here."
								: `Reads ${read}. ${status.read_at ? `Last read ${describeWhen(status.read_at)}.` : "Nothing was read yet."}`}
						</p>
						{!status.ended &&
							assistantBox(
								status.assistant_reads,
								(allowed) =>
									setAssistant.mutate(allowed, {
										onError: (err) => toast.error(describeError(err, "That wasn't saved")),
									}),
								setAssistant.isPending,
							)}
					</>
				)}
			</Panel>

			<Dialog
				open={asking === "connect"}
				onClose={() => setAsking(null)}
				title="Connect Google Health"
				contentClassName="sm:w-full sm:max-w-[440px]"
			>
				<div className="space-y-3">
					<p className={BODY}>
						{APP_NAME} will read three figures a day: how long and how well you slept, your HRV and
						your resting heart rate. It starts with the last week and reads again while you look at
						them, and for {ASSISTANT_NAME} if you allow it below. It never writes to Google Health.
					</p>
					<p className={BODY}>
						They are kept with your account and shown to you alone, in Insights and in the companion
						app. No organisation you belong to sees them. You can disconnect whenever you like, and
						delete them then.
					</p>
					{assistantBox(assistantReads, setAssistantReads)}
				</div>
				<div className="flex justify-end gap-2.5 mt-[18px]">
					<Button type="button" variant="secondary" size="sm" onClick={() => setAsking(null)}>
						Cancel
					</Button>
					<Button type="button" size="sm" onClick={goToGoogle} disabled={leaving}>
						Agree and go to Google
					</Button>
				</div>
			</Dialog>

			<Dialog
				open={asking === "disconnect" || asking === "delete"}
				onClose={() => setAsking(null)}
				title={asking === "delete" ? "Delete the days kept?" : "Disconnect Google Health?"}
				contentClassName="sm:w-full sm:max-w-[440px]"
			>
				<p className={BODY}>
					{asking === "delete"
						? "The sleep and heart figures read from Google Health are deleted for good."
						: "Nothing more is read. The days read so far can stay with your account, where you still see them, or be deleted for good."}
				</p>
				<div className="flex flex-wrap justify-end gap-2.5 mt-[18px]">
					<Button type="button" variant="secondary" size="sm" onClick={() => setAsking(null)}>
						Cancel
					</Button>
					{asking === "disconnect" && (
						<Button
							type="button"
							variant="secondary"
							size="sm"
							disabled={disconnect.isPending}
							onClick={() => end("keep")}
						>
							Keep the days
						</Button>
					)}
					<Button
						type="button"
						variant="destructive"
						size="sm"
						disabled={disconnect.isPending}
						onClick={() => end("delete")}
					>
						Delete the days
					</Button>
				</div>
			</Dialog>
		</section>
	);
}
