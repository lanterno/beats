/**
 * Who uses the product (docs/backoffice.md § The pages, decided
 * 2026-11-16): every account with its address, when it was created, the
 * day it was last seen, its state and how many projects and sessions it
 * holds — for the people who run and market it, who need to know who the
 * users are and whether they come back. Counts and dates only: what is in
 * a project or a session is the person's, and nothing here opens it.
 *
 * The list itself is shared with the Accounts page (shared/ui/Everyone.tsx);
 * this page adds the counts above it and the doors below. "Last seen" is a
 * day, stamped at most once a day, and by a paired app or an assistant as by
 * their owner: that somebody used the product is said by who logged time.
 */

import { useQuery } from "@tanstack/react-query";
import { get } from "@/shared/api/client";
import type { HeardOf, HoursReport, SheetPresses } from "@/shared/api/schema";
import { whole } from "@/shared/lib/format";
import {
	doorName,
	heardByWeek,
	loggedLastWeek,
	peopleHeadline,
	pressedByWeek,
} from "@/shared/lib/usage";
import { Empty, Failed, figure, Loading, Page, Panel, Table } from "@/shared/ui";
import { Everyone, useEveryone } from "@/shared/ui/Everyone";

function Tile({ label, value }: { label: string; value: string }) {
	return (
		<Panel className="flex flex-col gap-1.5 px-5 py-4">
			<p className="text-[13px] text-ink-muted">{label}</p>
			<p className="font-heading text-[28px] leading-none font-extrabold">{value}</p>
		</Panel>
	);
}

export function People() {
	const { data, error, refetch } = useEveryone();
	// The title does without it until it answers, and if it doesn't.
	const weeks = useQuery({
		queryKey: ["hours", "week", 2],
		queryFn: () => get<HoursReport>("/api/operator/hours?unit=week&periods=2"),
	});
	const heard = useQuery({
		queryKey: ["heard-of"],
		queryFn: () => get<HeardOf[]>("/api/operator/heard-of"),
	});
	const presses = useQuery({
		queryKey: ["sheet-presses"],
		queryFn: () => get<SheetPresses[]>("/api/operator/sheet-presses"),
	});
	if (error) return <Failed error={error} onRetry={() => refetch()} />;
	if (!data) return <Loading />;

	return (
		<Page
			title={peopleHeadline(data.total, loggedLastWeek(weeks.data))}
			lead="Every account, when it was made, when it was last seen and how much it holds. Seen counts an app or an assistant left running, too. What is inside a project or a session is the person's and is not on this page."
		>
			<section className="grid grid-cols-1 gap-[18px] sm:grid-cols-2 lg:grid-cols-4">
				<Tile label="Accounts" value={whole(data.total)} />
				<Tile label="New in the last 30 days" value={whole(data.created_last_30d)} />
				<Tile label="Seen in the last 7 days" value={whole(data.seen_last_7d)} />
				<Tile label="Seen in the last 30 days" value={whole(data.seen_last_30d)} />
			</section>
			<Everyone raised />
			<Panel
				title="Where they heard of it"
				note="One tap after a first finished session, by the week it was given in. Kept as these numbers only, so nobody's answer can be looked up. Whoever skipped it or asks not to be tracked is not in it."
			>
				{heard.error ? (
					<Failed error={heard.error} onRetry={() => heard.refetch()} />
				) : (
					<Table
						head={["Week of", "Answers"]}
						rows={heardByWeek(heard.data ?? []).map((one) => [one.week, one.said])}
						empty={<Empty title={heard.data ? "Nobody has answered yet." : "Reading…"} />}
					/>
				)}
			</Panel>
			<Panel
				title="What the month sheet's readers want"
				note="Presses on the three links under the public month sheet, by week. They come from visitors with no account, and nothing about them is kept."
			>
				{presses.error ? (
					<Failed error={presses.error} onRetry={() => presses.refetch()} />
				) : (
					<Table
						head={["Week of", "Presses"]}
						rows={pressedByWeek(presses.data ?? []).map((one) => [one.week, one.said])}
						empty={<Empty title={presses.data ? "Nobody has pressed one yet." : "Reading…"} />}
					/>
				)}
			</Panel>
			<Panel
				title="Accounts with only one way in"
				note="Whom switching that door off would shut out. Two passkeys are one door; somebody who can get in through another is not counted."
			>
				<Table
					head={["The only way in", figure("Accounts")]}
					rows={data.only_door.map((door) => [doorName(door), whole(door.accounts)])}
					empty={<Empty title="No account has only one way in." />}
				/>
			</Panel>
		</Page>
	);
}
