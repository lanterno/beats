import { Link } from "react-router";
import {
	type AssistantRequest,
	describeAsked,
	describeWhenAsked,
	useWaitingRequests,
} from "@/entities/assistant-request";
import { useProjectNames } from "./AssistantReach";
import { LABEL, LINKISH, LIST } from "./styles";

/**
 * What assistants wait for the person to approve, each leading to the page it
 * is decided on. Nothing at all while there is none.
 */
export function WaitingRequests() {
	const { data: requests } = useWaitingRequests();
	if (!requests?.length) return null;
	return <RequestList requests={requests} />;
}

/** Apart from `WaitingRequests` so that the archived projects are read only to name one. */
function RequestList({ requests }: { requests: AssistantRequest[] }) {
	const { names } = useProjectNames();
	const nameOf = (id: string) => names.get(id) ?? "a project";
	return (
		<section aria-label="Waiting for you">
			<h3 className={LABEL}>Waiting for you</h3>
			<ul className={LIST}>
				{requests.map((r) => (
					<li key={r.id} className="flex items-center gap-3 py-2 text-[12.5px]">
						<div className="min-w-0 flex-1 break-words text-foreground">
							<span className="font-bold">{r.assistant}</span> asks to{" "}
							{describeAsked(r.change, nameOf)}
							<div className="text-muted-foreground">{describeWhenAsked(r.change)}</div>
						</div>
						<Link to={`/assistant-requests/${r.id}`} className={LINKISH}>
							Review
						</Link>
					</li>
				))}
			</ul>
		</section>
	);
}
