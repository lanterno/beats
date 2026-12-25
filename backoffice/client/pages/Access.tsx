/**
 * Who can get in (docs/backoffice.md § The pages): who can reach this back
 * office and what each role may do. The switches it held until 2026-12-25 are
 * on Limits and abuse.
 *
 * The access review the mock drew as a checklist is here as a list to read
 * down: nothing records that you did it (docs/backoffice.md § What it does
 * not keep), and a box that stored nothing would only pretend.
 */

import { useQuery } from "@tanstack/react-query";
import { get } from "@/shared/api/client";
import type { AccessEntry } from "@/shared/api/schema";
import { Chip, Facts, Failed, Loading, Page, Pair, Panel, Prose, Table } from "@/shared/ui";

/** Who, if anyone, can sign in: the page's first sentence. */
export function accessHeadline(entries: AccessEntry[]): string {
	const operators = entries.filter((e) => e.role === "operator").length;
	if (entries.length === 0) return "Nobody is on the allowlist.";
	if (entries.length === 1) return "One person can reach this.";
	return `${entries.length} people can reach this, ${operators === 1 ? "one of them an operator" : `${operators} of them operators`}.`;
}

export function Access() {
	const access = useQuery({
		queryKey: ["access"],
		queryFn: () => get<AccessEntry[]>("/api/operator/access"),
	});
	if (access.error) return <Failed error={access.error} onRetry={() => access.refetch()} />;
	if (!access.data) return <Loading />;

	return (
		<Page
			title={accessHeadline(access.data)}
			lead="Who can reach the back office, and what they can do there."
		>
			<Pair>
				<Panel
					title="The allowlist"
					note="Read off the allowlist this deployment was started with. Changing it is a deploy."
				>
					<Table
						head={["Person", "Role"]}
						rows={access.data.map((e) => [
							e.email,
							<Chip key="r">{e.role === "operator" ? "Operator" : "Viewer"}</Chip>,
						])}
						empty={<Prose>Nobody.</Prose>}
					/>
					<Prose>
						The privacy text names one operator. It has to name anyone else before they are added.
					</Prose>
				</Panel>
				<Panel title="What each role can do">
					<Table
						head={["Can they", "Viewer", "Operator"]}
						rows={[
							["Read every page", "Yes", "Yes"],
							["Review a command", "No", "Yes"],
							["Run a command", "No", "Yes"],
							["Throw a switch", "No", "Yes"],
						]}
						empty={null}
					/>
				</Panel>
			</Pair>
			<Pair>
				<Panel title="How the door works">
					<Facts
						items={[
							["Sign-in", "Google, in front of the whole site"],
							["Allowed by", "Google account id, on the list above"],
							["Deployment", "Separate from the product"],
							["Can sign in as a user", "No, it holds no session key"],
							["Second approver", "None. One operator acts alone, and the audit is the check"],
						]}
					/>
				</Panel>
				<Panel title="Access review">
					<Prose>
						A list to read down, once a quarter. Nothing here remembers that you did it: ticking a
						box would store nothing.
					</Prose>
					<ul className="list-disc px-6 pb-5 pl-11 text-[14px]">
						<li>Everyone listed still needs access.</li>
						<li>The audit since the last review holds nothing unexplained.</li>
						<li>The privacy text still names the right people.</li>
					</ul>
				</Panel>
			</Pair>
		</Page>
	);
}
