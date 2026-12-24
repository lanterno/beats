/**
 * Inbox — unified dashboard card surfacing intelligence outputs.
 *
 * Aggregates patterns, daily suggestions, and project-health alerts from
 * `GET /api/intelligence/inbox`. Dismissals for all three kinds persist
 * server-side (`POST /api/intelligence/inbox/{id}/dismiss`), so a dismissed
 * item stays gone across reloads and devices — the optimistic cache update
 * hides it instantly.
 *
 * What an assistant waits for the person to approve comes first
 * (docs/mcp.md). It is no insight and has no dismissal: it goes once it is
 * approved or declined on its own page, or lapses.
 *
 * Then a timer the daemon offers, while none runs (daemon/README.md § The timer
 * offer). It lapses in half an hour, so its dismissal stays in this browser.
 */

import {
	AlertTriangle,
	Bot,
	Inbox as InboxIcon,
	Lightbulb,
	Sparkles,
	Timer,
	X,
} from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, useNavigate } from "react-router";
import {
	type AssistantRequest,
	describeAsked,
	describeWhenAsked,
	useWaitingRequests,
} from "@/entities/assistant-request";
import { type InboxItem, useDismissInboxItem, useInbox } from "@/entities/intelligence";
import { useProjects } from "@/entities/project";
import { type TimerOffer, useTimerOffers } from "@/entities/session";
import { useTimerControls } from "@/features/timer";
import { cn } from "@/shared/lib";
import { Panel } from "@/shared/ui";

const LABEL = "font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground";

const CTA =
	"mt-1.5 inline-block text-accent-ink text-[12.5px] font-bold hover:underline underline-offset-[3px] rounded-full focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";

const ICONS: Record<string, ReactNode> = {
	pattern: <Sparkles className="w-4 h-4" />,
	suggestion: <Lightbulb className="w-4 h-4" />,
	project_health: <AlertTriangle className="w-4 h-4" />,
};

// Severity is carried by the icon's ink — persimmon only where something is
// wrong — and the items are rows on hairlines, not boxes.
const SEVERITY_STYLES: Record<string, string> = {
	high: "text-destructive",
	medium: "text-foreground",
	low: "text-muted-foreground",
};

function RequestRow({ request }: { request: AssistantRequest }) {
	const { data: projects } = useProjects();
	const nameOf = (id: string) => projects?.find((p) => p.id === id)?.name ?? "a project";
	return (
		<li className="border-t border-border first:border-t-0 py-2.5 text-sm flex items-start gap-2.5">
			<Bot className="w-4 h-4 mt-0.5 shrink-0 text-foreground" aria-hidden="true" />
			<div className="flex-1 min-w-0 break-words">
				<div className="font-bold text-foreground">
					{request.assistant} asks to {describeAsked(request.change, nameOf)}
				</div>
				<div className="text-muted-foreground text-[13px] mt-0.5">
					{describeWhenAsked(request.change)}
				</div>
				<Link to={`/assistant-requests/${request.id}`} className={CTA}>
					Approve or decline →
				</Link>
			</div>
		</li>
	);
}

const DISMISS =
	"shrink-0 grid place-items-center w-6 h-6 rounded-full text-muted-foreground hover:bg-sidebar-accent hover:text-foreground opacity-60 group-hover:opacity-100 focus-visible:opacity-100 transition focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";

const ANSWERED_KEY = "beats.timer-offer-answered";

/** The newest offer not answered here yet, and the way to answer it. */
function useOffer(): { offer: TimerOffer | null; start: () => void; dismiss: () => void } {
	const timer = useTimerControls();
	const idle = timer !== null && timer.runningProjectId === null;
	const newest = useTimerOffers(idle).data?.[0];
	const [answered, setAnswered] = useState(() => {
		try {
			return localStorage.getItem(ANSWERED_KEY);
		} catch {
			return null;
		}
	});
	const offer = idle && newest && newest.id !== answered ? newest : null;
	const dismiss = () => {
		if (!offer) return;
		setAnswered(offer.id);
		try {
			localStorage.setItem(ANSWERED_KEY, offer.id);
		} catch {
			// Answered until the page is loaded again.
		}
	};
	const start = async () => {
		if (offer && (await timer?.play(offer.project_id))) dismiss();
	};
	return { offer, start, dismiss };
}

function OfferRow({ offer, start, dismiss }: ReturnType<typeof useOffer> & { offer: TimerOffer }) {
	return (
		<li className="group border-t border-border first:border-t-0 py-2.5 text-sm flex items-start gap-2.5">
			<Timer className="w-4 h-4 mt-0.5 shrink-0 text-foreground" aria-hidden="true" />
			<div className="flex-1 min-w-0 break-words">
				<div className="font-bold text-foreground">Working on {offer.project_name}?</div>
				<div className="text-muted-foreground text-[13px] mt-0.5">
					Your computer saw you focused, and no timer is running.
				</div>
				<button type="button" onClick={start} className={CTA}>
					Start the timer →
				</button>
			</div>
			<button
				type="button"
				aria-label={`Dismiss the timer offer for ${offer.project_name}`}
				onClick={dismiss}
				className={DISMISS}
			>
				<X className="w-3.5 h-3.5" />
			</button>
		</li>
	);
}

export function Inbox() {
	const { data, isLoading } = useInbox();
	const dismissItem = useDismissInboxItem();
	const navigate = useNavigate();

	const requests = useWaitingRequests().data ?? [];
	const { offer, start, dismiss } = useOffer();

	const visible: InboxItem[] = data?.items ?? [];
	const count = requests.length + (offer ? 1 : 0) + visible.length;

	if (isLoading && requests.length === 0 && !offer) return null;
	if (count === 0) return null;

	return (
		<section aria-label="Inbox">
			<Panel className="h-full">
				<header className="flex items-center gap-2 mb-2">
					<InboxIcon className="w-3.5 h-3.5 text-muted-foreground" />
					<h2 className={LABEL}>Inbox</h2>
					<span className="ml-auto text-xs font-medium text-muted-foreground">
						{count} {count === 1 ? "item" : "items"}
					</span>
				</header>

				<ul className="flex flex-col">
					{requests.map((request) => (
						<RequestRow key={request.id} request={request} />
					))}
					{offer && <OfferRow offer={offer} start={start} dismiss={dismiss} />}
					{visible.map((item: InboxItem) => (
						<li
							key={item.id}
							className="group relative border-t border-border first:border-t-0 py-2.5 text-sm"
						>
							<div className="flex items-start gap-2.5">
								<span
									className={cn(
										"mt-0.5 shrink-0",
										SEVERITY_STYLES[item.severity] ?? SEVERITY_STYLES.low,
									)}
								>
									{ICONS[item.kind] ?? <Sparkles className="w-4 h-4" />}
								</span>
								<div className="flex-1 min-w-0">
									<div className="font-bold text-foreground">{item.title}</div>
									<div className="text-muted-foreground text-[13px] mt-0.5">{item.body}</div>
									{item.cta_label && item.cta_href ? (
										<button
											type="button"
											onClick={() => navigate(item.cta_href as string)}
											className={CTA}
										>
											{item.cta_label} →
										</button>
									) : null}
								</div>
								<button
									type="button"
									aria-label={`Dismiss ${item.title}`}
									onClick={() => dismissItem.mutate(item.id)}
									className={DISMISS}
								>
									<X className="w-3.5 h-3.5" />
								</button>
							</div>
						</li>
					))}
				</ul>
			</Panel>
		</section>
	);
}
