/**
 * AssistantRequestPage — `/assistant-requests/:id`, the link an assistant gives
 * the person when it wants to change their figures (docs/mcp.md). It shows the
 * change as it would be written, and Approve writes it; nothing on it can be
 * edited. No words of the assistant's are on it but the name it is
 * listed under in Settings, since something it read may have told it what to ask.
 * One that signed in chose that name itself, so the site it comes from is under it.
 *
 * What is on screen follows the request's own state, never which button was
 * pressed, so a request decided in another tab, twice, or only in part reads
 * as what became of it.
 */
import { useRef } from "react";
import { Link, useParams } from "react-router";
import {
	type AssistantRequest,
	describeAsked,
	useAssistantRequest,
	useDecideRequest,
	whereItShows,
} from "@/entities/assistant-request";
import { useArchivedProjects, useProjects } from "@/entities/project";
import { ApiError, describeError, isUnreachable, waitingFor } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { describeWhen, formatShortDate, mondayOfIso, todayIso } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { ChangeDetails, type ProjectNames } from "./ChangeDetails";
import { LEAD, LINKISH, TITLE } from "./styles";

export default function AssistantRequestPage() {
	const { id = "" } = useParams<{ id: string }>();
	return (
		<div className="max-w-xl mx-auto px-4 sm:px-6 py-10">
			<RequestById key={id} id={id} />
		</div>
	);
}

function RequestById({ id }: { id: string }) {
	const request = useAssistantRequest(id);
	const projects = useProjects();
	const archived = useArchivedProjects();

	if (request.error instanceof ApiError && request.error.isNotFound()) {
		return (
			<Panel role="alert" padding="px-6 py-[22px]" className="space-y-3">
				<h1 className={TITLE}>This request isn't here</h1>
				<p className={LEAD}>
					It may be for another account, it may be days old, or its assistant was disconnected.
					Nothing can be approved here.
				</p>
				<Link to="/app" className={LINKISH}>
					Go to Today
				</Link>
			</Panel>
		);
	}
	const waiting = waitingFor(request) ?? waitingFor(projects);
	if (waiting === "failed") {
		return (
			<Panel role="alert" padding="px-6 py-[22px]" className="space-y-3">
				<p className="text-sm font-bold text-foreground">The request could not be loaded.</p>
				<p className={LEAD}>
					{describeError(request.error ?? projects.error, "The server refused it.")}
				</p>
				<Button
					variant="outline"
					size="sm"
					onClick={() => (request.isError ? request.refetch() : projects.refetch())}
				>
					Try again
				</Button>
			</Panel>
		);
	}
	// The archived projects only give a name that the others do not have, so
	// failing to read them holds nothing up.
	if (waiting || !request.data || archived.isPending) {
		return (
			<Panel role="status" padding="px-6 py-[22px]">
				<p className="text-sm font-medium text-muted-foreground">
					{waiting === "unreachable" ? "Can't reach the server. Trying again…" : "Loading…"}
				</p>
			</Panel>
		);
	}
	const known: ProjectNames = new Map(
		[...(archived.data ?? []), ...(projects.data ?? [])].map((p) => [p.id, p]),
	);
	return <Request request={request.data} projects={known} />;
}

function Request({ request, projects }: { request: AssistantRequest; projects: ProjectNames }) {
	const decide = useDecideRequest(request.id);
	const sent = useRef(false);
	const { assistant, clientDomain, change, state } = request;
	const pending = state === "pending";

	// Held here and not by `isPending`, which a second click can come before.
	const send = (decision: "approve" | "decline") => {
		if (sent.current) return;
		sent.current = true;
		decide.mutate(decision, {
			onSettled: () => {
				sent.current = false;
			},
		});
	};

	return (
		<Panel padding="px-6 py-[22px]" className="space-y-4">
			<div className="space-y-1">
				<h1 className={TITLE}>
					{assistant} {pending ? "asks" : "asked"} to{" "}
					{describeAsked(change, (id) => projects.get(id)?.name ?? "a project that is gone")}
				</h1>
				{clientDomain && (
					<p className={LEAD}>
						This assistant comes from{" "}
						<span className="font-bold text-foreground">{clientDomain}</span>.
					</p>
				)}
			</div>

			<ChangeDetails request={request} projects={projects} />

			{!pending ? (
				<Outcome request={request} />
			) : (
				<>
					{change.kind === "unknown" ? (
						<p className={LEAD}>
							This page can't show what would change, so it can't be approved here. Reload the page,
							and if it still can't, try again later.
						</p>
					) : (
						<p className={LEAD}>
							Nothing is written until you approve it, so approve only what you asked for. It waits
							until {describeWhen(request.expiresAt)}.
						</p>
					)}
					{decide.error && (
						<p role="alert" className="text-[13px] font-bold text-destructive-ink">
							{isUnreachable(decide.error)
								? "The server couldn't be reached. Try again."
								: describeError(decide.error, "That did not work. Try again.")}
						</p>
					)}
					<div className="flex flex-wrap gap-2">
						{change.kind !== "unknown" && (
							<Button onClick={() => send("approve")} disabled={decide.isPending}>
								{decide.isPending && decide.variables === "approve" ? "Approving…" : "Approve"}
							</Button>
						)}
						<Button variant="secondary" onClick={() => send("decline")} disabled={decide.isPending}>
							{decide.isPending && decide.variables === "decline" ? "Declining…" : "Decline"}
						</Button>
					</div>
				</>
			)}
		</Panel>
	);
}

/** What became of it, and where to go from here. */
function Outcome({ request }: { request: AssistantRequest }) {
	const { assistant, change, state } = request;
	const shows = state === "approved" ? whereItShows(change, mondayOfIso(todayIso())) : null;
	return (
		<div role="status" className="space-y-3">
			<p className="text-sm font-bold text-foreground">{outcomeText(request)}</p>
			{state !== "expired" && <p className={LEAD}>You can go back to {assistant} now.</p>}
			{shows && (
				<Link to={shows.to} className={LINKISH}>
					{shows.label}
				</Link>
			)}
		</div>
	);
}

function outcomeText({
	assistant,
	change,
	state,
	written,
	decidedAt,
	expiresAt,
}: AssistantRequest) {
	const when = decidedAt ? ` ${describeWhen(decidedAt)}` : "";
	if (state === "declined") return `Declined${when}. Nothing was written.`;
	if (state === "expired") {
		return `This expired ${describeWhen(expiresAt)}, and nothing was written. Ask ${assistant} to send it again.`;
	}
	if (written === 0) {
		return `Approved${when}, but ${APP_NAME} can't confirm that it was written. Look before you ask for it again.`;
	}
	if (change.kind === "days-off" && written < change.days.length) {
		const marked = change.days.slice(0, written).map(formatShortDate).join(", ");
		return `Approved${when}, but only ${written} of the ${change.days.length} days were marked: ${marked}. Mark the rest on the project's page.`;
	}
	return `Approved${when}, and it's written.`;
}
