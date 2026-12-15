import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type { ApiAssistantChange } from "@/shared/api";
import { describeWhen } from "@/shared/lib";
import { useProjectNames } from "./AssistantReach";
import { describeChange, fetchChanges } from "./assistantChanges";
import { LABEL, LINKISH, LIST } from "./styles";

const SHOWN_AT_FIRST = 3;

/**
 * What assistants changed lately, under the list of them in Settings, which
 * their changes outlive. Nothing at all while there is none to show, or none
 * that can be read. Read again on coming back to the tab, since the person may
 * be coming from the assistant.
 */
export function RecentChanges() {
	const { data: changes } = useQuery({
		queryKey: ["assistant-changes"],
		queryFn: fetchChanges,
		staleTime: 0,
		refetchOnWindowFocus: true,
	});
	if (!changes?.length) return null;
	return <ChangeList changes={changes} />;
}

/** Apart from `RecentChanges` so that the archived projects are read only to name one. */
function ChangeList({ changes }: { changes: ApiAssistantChange[] }) {
	const [all, setAll] = useState(false);
	const { names, complete } = useProjectNames();
	const nameOf = (id: string) =>
		names.get(id) ?? (complete ? "a project that is gone" : "a project");
	return (
		<div>
			<h3 className={LABEL}>Recent changes</h3>
			<ul aria-label="Recent changes" className={LIST}>
				{(all ? changes : changes.slice(0, SHOWN_AT_FIRST)).map((c) => (
					<li key={c.id} className="py-2 text-[12.5px] text-foreground break-words">
						<span className="font-bold">{c.assistant}</span>
						{c.client_domain && ` from ${c.client_domain}`} {describeChange(c, nameOf)},{" "}
						<span className="text-muted-foreground">{describeWhen(c.at)}</span>
					</li>
				))}
			</ul>
			{changes.length > SHOWN_AT_FIRST && (
				<button type="button" onClick={() => setAll(!all)} className={LINKISH}>
					{all ? "Show fewer" : "Show more"}
				</button>
			)}
		</div>
	);
}
