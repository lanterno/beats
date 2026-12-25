/**
 * Who has an account, and the way to one of them (docs/backoffice.md § The
 * pages, People).
 *
 * On top is the lookup, by exact address or id: the common way in is a support
 * or erasure mail carrying a full address. The address travels in the POST
 * body, never a URL a request log keeps for thirty days. It finds an address
 * that is not an account's main one, or was taken off lately, which no list
 * shows.
 *
 * Under it is every account, with counts and dates only: what is in a project
 * or a session is the person's, and nothing here opens it. What the list shows
 * is kept in the address, which names nobody. "Last seen" is a day, stamped at
 * most once a day, and by a paired app or an assistant as by their owner: that
 * somebody used the product is said by who logged time.
 *
 * Opening an account is a read, and reads are not recorded; the page says so,
 * because the absence is a decision and not an oversight. "You opened
 * recently" is this browser's own list of ids (shared/lib/recent.ts).
 */

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { get, post } from "@/shared/api/client";
import type { AccountMatch, AccountsReport, HoursReport } from "@/shared/api/schema";
import { WHOSE_MAIL } from "@/shared/lib/addresses";
import { dayOf, whole } from "@/shared/lib/format";
import { type Opened, RECENT_DAYS, readRecent } from "@/shared/lib/recent";
import {
	doorName,
	everyoneNote,
	loggedLastWeek,
	pageOf,
	peopleHeadline,
	SHOWN,
	type SortKey,
	showing,
	sortRows,
} from "@/shared/lib/usage";
import {
	buttonClass,
	day,
	Empty,
	Failed,
	figure,
	Id,
	Page,
	Pair,
	Panel,
	Prose,
	Standing,
	StateChip,
	Table,
	TextField,
	unseen,
} from "@/shared/ui";
import { Answer } from "@/shared/ui/Answer";

/** The most rows the API answers (`limit` on GET /api/operator/accounts). */
const EVERYONE_LIMIT = 2000;

const SORTS: ReadonlyArray<{ id: SortKey; label: string }> = [
	{ id: "created", label: "Newest" },
	{ id: "seen", label: "Last seen" },
	{ id: "projects", label: "Most projects" },
	{ id: "sessions", label: "Most sessions" },
];

/** A Mongo id, typed straight in. Anything else is treated as an address. */
const IDENTIFIER = /^[0-9a-f]{24}$/i;

/** What the operator typed: an id opens a page, an address needs the lookup. */
export function looksLikeId(typed: string): boolean {
	return IDENTIFIER.test(typed.trim());
}

/** Finds the account a mail is about. */
function Lookup() {
	const [typed, setTyped] = useState("");
	const navigate = useNavigate();
	const lookup = useMutation({
		mutationFn: (address: string) =>
			post<AccountMatch[]>("/api/operator/accounts/lookup", { email: address }),
	});

	const submit = (e: React.FormEvent) => {
		e.preventDefault();
		const wanted = typed.trim();
		if (!wanted) return;
		if (looksLikeId(wanted)) {
			// As the API writes it: what an account holds is counted by its id as it
			// stands.
			navigate(`/accounts/${wanted.toLowerCase()}`);
			return;
		}
		lookup.mutate(wanted);
	};

	return (
		<Panel raised>
			<form className="flex flex-wrap items-end gap-3 px-6 pt-5 pb-4" onSubmit={submit}>
				<TextField
					label="Exact address or account id"
					value={typed}
					onChange={(e) => setTyped(e.target.value)}
					placeholder="maya@example.com"
					autoComplete="off"
					spellCheck={false}
					className="min-w-[18rem] flex-1"
				/>
				<button type="submit" disabled={lookup.isPending} className={buttonClass("primary")}>
					{lookup.isPending ? "Looking…" : "Find this account"}
				</button>
			</form>
			{lookup.error ? <Failed bare error={lookup.error} /> : null}
			{lookup.data ? (
				<div className="border-t border-hairline pt-2">
					<Table
						head={[
							"Account",
							"That address",
							day("Created"),
							day("Last seen"),
							"State",
							unseen("Open it"),
						]}
						rows={lookup.data.map((m) => [
							<span key="who" className="inline-block min-w-[13rem] break-all">
								{m.email}
							</span>,
							<Standing key="proved" of={m} />,
							dayOf(m.created_at),
							dayOf(m.last_seen_on),
							<StateChip key="state" suspended={m.suspended} finished={m.finished} />,
							<Link key="open" to={`/accounts/${m.id}`} className={buttonClass("secondary")}>
								Open this account
							</Link>,
						])}
						empty={
							<Empty title="No account has that address.">
								It has to match exactly, so check it against the mail it came in. Several accounts
								can carry one address, and all of them would show here.
							</Empty>
						}
					/>
					{lookup.data.length > 1 ? <Prose>{WHOSE_MAIL}</Prose> : null}
				</div>
			) : null}
		</Panel>
	);
}

function Recent({ entries }: { entries: Opened[] }) {
	return (
		<Panel
			title="You opened recently"
			note={`Ids only, kept in this browser, cleared after ${RECENT_DAYS} days. It is not a record of anything: only you can see it.`}
		>
			<Table
				head={["Account", day("Opened")]}
				rows={entries.map((e) => [
					<Link key={e.id} to={`/accounts/${e.id}`} className="link">
						<Id>{e.id}</Id>
					</Link>,
					e.day,
				])}
				empty={<Empty title="Nothing yet.">An account you open shows up here for a week.</Empty>}
			/>
		</Panel>
	);
}

function Tile({ label, value }: { label: string; value: string }) {
	return (
		<Panel className="flex flex-col gap-1.5 px-5 py-4">
			<p className="text-[13px] text-ink-muted">{label}</p>
			<p className="font-heading text-[28px] leading-none font-extrabold">{value}</p>
		</Panel>
	);
}

function Pills<T extends string>({
	legend,
	of,
	chosen,
	onChoose,
}: {
	legend: string;
	of: ReadonlyArray<{ id: T; label: string; count?: number }>;
	chosen: T;
	onChoose: (id: T) => void;
}) {
	return (
		<fieldset className="flex flex-wrap items-center gap-1">
			<legend className="sr-only">{legend}</legend>
			{of.map(({ id, label, count }) => (
				<button
					key={id}
					type="button"
					aria-pressed={id === chosen}
					onClick={() => onChoose(id)}
					className={`inline-flex h-9 items-center gap-1.5 rounded-full px-3.5 text-[14px] ${
						id === chosen ? "bg-wash-strong font-bold" : "hover:bg-wash"
					}`}
				>
					{label}
					{count === undefined ? null : <span className="font-heading">{whole(count)}</span>}
				</button>
			))}
		</fieldset>
	);
}

/** Every account, cut down and sorted by the reader, a page at a time. */
function Everyone({ report }: { report: AccountsReport }) {
	const [params, setParams] = useSearchParams();
	const shown = SHOWN.find(({ id }) => id === params.get("show"))?.id ?? "all";
	const sort = SORTS.find(({ id }) => id === params.get("sort"))?.id ?? "created";
	const now = new Date();
	const found = sortRows(showing(report.rows, shown, now), sort);
	const { page, pages, rows } = pageOf(found, Number(params.get("page") ?? 1));

	/** Another choice starts on its first page; what is usual is left out. */
	const choose = (next: { show?: string; sort?: string; page?: number }) =>
		setParams(
			(old) => {
				const kept = new URLSearchParams(old);
				kept.delete("page");
				if (next.show) kept.set("show", next.show);
				if (next.sort) kept.set("sort", next.sort);
				if (next.page && next.page > 1) kept.set("page", String(next.page));
				if (kept.get("show") === "all") kept.delete("show");
				if (kept.get("sort") === "created") kept.delete("sort");
				return kept;
			},
			{ replace: true, preventScrollReset: true },
		);

	return (
		<>
			<div className="flex flex-col gap-1 px-6 pb-2">
				<Pills
					legend="Show"
					of={SHOWN.map((s) => ({ ...s, count: showing(report.rows, s.id, now).length }))}
					chosen={shown}
					onChoose={(show) => choose({ show })}
				/>
				<Pills legend="Sort by" of={SORTS} chosen={sort} onChoose={(by) => choose({ sort: by })} />
			</div>
			<Table
				head={[
					"Account",
					day("Created"),
					day("Last seen"),
					figure("Projects"),
					figure("Sessions"),
					"State",
				]}
				rows={rows.map((r) => [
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
					<StateChip key="state" suspended={r.suspended} finished={r.finished} />,
				])}
				empty={
					<Empty title={report.rows.length === 0 ? "Nobody has an account yet." : "Nobody."} />
				}
			/>
			{pages > 1 ? (
				<nav aria-label="Pages of the list" className="flex items-center gap-3 px-6 pb-5">
					<button
						type="button"
						disabled={page === 1}
						onClick={() => choose({ page: page - 1 })}
						className={buttonClass("secondary")}
					>
						Before
					</button>
					<span className="text-[14px]">
						{page} of {pages}
					</span>
					<button
						type="button"
						disabled={page === pages}
						onClick={() => choose({ page: page + 1 })}
						className={buttonClass("secondary")}
					>
						Next
					</button>
				</nav>
			) : null}
		</>
	);
}

export function People() {
	// Read once per mount: it changes when you open an account, and opening
	// one leaves this page.
	const [recent] = useState(() => readRecent());
	const everyone = useQuery({
		queryKey: ["people", EVERYONE_LIMIT],
		queryFn: () => get<AccountsReport>(`/api/operator/accounts?limit=${EVERYONE_LIMIT}`),
	});
	// The title does without it until it answers, and if it doesn't.
	const weeks = useQuery({
		queryKey: ["hours", "week", 2],
		queryFn: () => get<HoursReport>("/api/operator/hours?unit=week&periods=2"),
	});
	const data = everyone.data;

	// The lookup asks the API for itself, so it stands whatever the list does.
	return (
		<Page
			title={data ? peopleHeadline(data.total, loggedLastWeek(weeks.data)) : "People"}
			lead="Find somebody by the whole address or the account id, or pick them from the list. There is no search over what anyone wrote."
		>
			<Lookup />
			{data ? (
				<section className="grid grid-cols-1 gap-[18px] sm:grid-cols-2 lg:grid-cols-4">
					<Tile label="Accounts" value={whole(data.total)} />
					<Tile label="New in the last 30 days" value={whole(data.created_last_30d)} />
					<Tile label="Seen in the last 7 days" value={whole(data.seen_last_7d)} />
					<Tile label="Seen in the last 30 days" value={whole(data.seen_last_30d)} />
				</section>
			) : null}
			<Panel
				title="Everyone"
				note={
					data
						? `${everyoneNote({ ...data, listed: data.rows.length })} Seen counts an app or an assistant left running, too.`
						: undefined
				}
			>
				<Answer of={everyone}>{(report) => <Everyone report={report} />}</Answer>
			</Panel>
			<Pair>
				<Recent entries={recent} />
				<Panel title="What you will see">
					<Prose>
						State, dates, counts, spend, connected services, devices and memberships. Enough to fix
						what is wrong.
					</Prose>
					<Prose>
						Not sessions, projects, notes, or coach conversations. Those belong to the person, and
						nothing here can open them.
					</Prose>
					<p className="px-6 pb-5 text-[14px] text-ink-muted">
						Opening an account is a read, and reads are not recorded. The audit holds what was{" "}
						<em>done</em>.
					</p>
				</Panel>
			</Pair>
			{data ? (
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
			) : null}
		</Page>
	);
}
