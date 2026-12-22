/**
 * Every account (docs/backoffice.md § The pages, People and Accounts): its
 * address, when it was created, the day it was last seen, how many projects
 * and sessions it holds, and its state, sorted by the column the reader picks,
 * each row opening the account's page. Counts and dates only: what is in a
 * project or a session is the person's. People and Accounts both show it, from
 * one request, so the two pages never disagree.
 */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { get } from "@/shared/api/client";
import type { AccountsReport } from "@/shared/api/schema";
import { dayOf, whole } from "@/shared/lib/format";
import { type SortKey, sortRows } from "@/shared/lib/usage";
import { Chip, day, Empty, Failed, figure, Loading, Panel, Table } from "@/shared/ui";

/** The most rows the API answers (`limit` on GET /api/operator/accounts). */
const EVERYONE_LIMIT = 2000;

const SORTS: ReadonlyArray<{ id: SortKey; label: string }> = [
	{ id: "created", label: "Newest" },
	{ id: "seen", label: "Last seen" },
	{ id: "projects", label: "Most projects" },
	{ id: "sessions", label: "Most sessions" },
];

export function useEveryone() {
	return useQuery({
		queryKey: ["people", EVERYONE_LIMIT],
		queryFn: () => get<AccountsReport>(`/api/operator/accounts?limit=${EVERYONE_LIMIT}`),
	});
}

/** The panel listing everyone; it fails on its own, inside the page. */
export function Everyone({ raised = false }: { raised?: boolean }) {
	const [sort, setSort] = useState<SortKey>("created");
	const { data, error, refetch } = useEveryone();

	const note = data
		? data.rows.length < data.total
			? `The newest ${whole(data.rows.length)} of ${whole(data.total)}.`
			: `All ${whole(data.total)}, newest first unless you sort them.`
		: undefined;
	return (
		<Panel raised={raised} title="Everyone" note={note}>
			{error ? (
				<Failed bare error={error} onRetry={() => refetch()} />
			) : !data ? (
				<Loading />
			) : (
				<>
					<fieldset className="flex flex-wrap gap-1 px-6 pb-2">
						<legend className="sr-only">Sort by</legend>
						{SORTS.map((s) => (
							<button
								key={s.id}
								type="button"
								aria-pressed={s.id === sort}
								onClick={() => setSort(s.id)}
								className={`h-9 rounded-full px-3.5 text-[14px] ${
									s.id === sort ? "bg-wash-strong font-bold" : "hover:bg-wash"
								}`}
							>
								{s.label}
							</button>
						))}
					</fieldset>
					<Table
						head={[
							"Account",
							day("Created"),
							day("Last seen"),
							figure("Projects"),
							figure("Sessions"),
							"State",
						]}
						rows={sortRows(data.rows, sort).map((r) => [
							<Link
								key={r.id}
								to={`/accounts/${r.id}`}
								className="link inline-block min-w-[13rem] break-all"
							>
								{r.email}
							</Link>,
							dayOf(r.created_at),
							dayOf(r.last_seen_on),
							whole(r.projects),
							whole(r.sessions),
							<Chip key="state" tone={r.suspended ? "owed" : "good"}>
								{r.suspended ? "Suspended" : "Active"}
							</Chip>,
						])}
						empty={<Empty title="Nobody has an account yet." />}
					/>
					{data.suspended > 0 ? (
						<p className="px-6 pb-5 text-[14px] text-ink-muted">
							{whole(data.suspended)} of them {data.suspended === 1 ? "is" : "are"} suspended.
						</p>
					) : null}
				</>
			)}
		</Panel>
	);
}
