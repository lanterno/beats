/**
 * The control plane's shell: a sidebar over the sky, as the app has it, and
 * one thing the app does not: "Back office" on every page at every width, so
 * an operator is never unsure which surface they are on.
 *
 * The sidebar is grouped by the question being asked — what is happening now,
 * who it is happening to, what the platform is doing, what we promised —
 * because the pages are reached by the job in hand and not by collection
 * (docs/backoffice.md § The pages). A place appears here only once its page
 * is built: a nav entry to a screen that does not exist yet is a promise the
 * API cannot keep.
 */

import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router";
import { Palette } from "@/app/Palette";
import { Access } from "@/pages/Access";
import { Account } from "@/pages/Account";
import { Audit } from "@/pages/Audit";
import { Capacity } from "@/pages/Capacity";
import { Compliance } from "@/pages/Compliance";
import { Jobs } from "@/pages/Jobs";
import { NotFound } from "@/pages/NotFound";
import { Organisation, Organisations } from "@/pages/Organisations";
import { People } from "@/pages/People";
import { Plan } from "@/pages/Plan";
import { Releases } from "@/pages/Releases";
import { Results } from "@/pages/Results";
import { Review } from "@/pages/Review";
import { RunbookPage, Runbooks } from "@/pages/Runbooks";
import { Today } from "@/pages/Today";
import { Trust } from "@/pages/Trust";
import { get } from "@/shared/api/client";
import type { OperatorMe, PlanState, QueueRow } from "@/shared/api/schema";
import { APP_NAME } from "@/shared/config/brand";
import { applyHour, type Hour, readHour } from "@/shared/lib/hour";
import { type Badge, type Entry, GROUPS, isUnder, placeOf, RECORDS } from "@/shared/lib/menu";
import { waitingForOwner } from "@/shared/lib/plan";
import { jobsOn, yours } from "@/shared/lib/queue";
import { deployment } from "@/shared/lib/where";
import {
	BrandMark,
	BuildingIcon,
	ChevronIcon,
	ClipboardIcon,
	ClockIcon,
	DatabaseIcon,
	FlagIcon,
	LinesIcon,
	LockIcon,
	MenuIcon,
	MonitorIcon,
	MoonIcon,
	PersonIcon,
	ShieldIcon,
	SunIcon,
} from "@/shared/ui/icons";

const queryClient = new QueryClient({
	defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

const ICONS: Record<string, typeof SunIcon> = {
	"/": SunIcon,
	"/plan": FlagIcon,
	"/results": LinesIcon,
	"/people": PersonIcon,
	"/organisations": BuildingIcon,
	"/releases": LinesIcon,
	"/capacity": DatabaseIcon,
	"/trust": ShieldIcon,
	"/jobs": ClockIcon,
	"/compliance": LockIcon,
	"/audit": LinesIcon,
	"/runbooks": ClipboardIcon,
	"/access": PersonIcon,
};

const HOURS = [
	{ id: "afternoon", label: "Afternoon", Icon: SunIcon },
	{ id: "dusk", label: "Dusk", Icon: MoonIcon },
	{ id: "system", label: "Follow the system", Icon: MonitorIcon },
] as const;

function HourPicker() {
	const [hour, setHour] = useState<Hour>(readHour);
	return (
		// biome-ignore lint/a11y/useSemanticElements: a fieldset cannot be a rounded flex track across browsers
		<div
			role="group"
			aria-label="Appearance"
			className="flex self-start rounded-full bg-wash p-0.5"
		>
			{HOURS.map(({ id, label, Icon }) => (
				<button
					key={id}
					type="button"
					title={label}
					aria-label={label}
					aria-pressed={hour === id}
					onClick={() => {
						setHour(id);
						applyHour(id);
					}}
					className={`flex size-10 items-center justify-center rounded-full ${hour === id ? "bg-panel-solid shadow-[var(--shadow-hairline)]" : ""}`}
				>
					<Icon />
				</button>
			))}
		</div>
	);
}

/**
 * Which deployment this is, said on every page. On a surface whose buttons
 * suspend people and queue erasures, "am I on production?" must never be a
 * question answered by reading the URL bar.
 */
function Where() {
	const where = deployment(window.location.hostname);
	return (
		<span
			className={`inline-flex h-8 items-center rounded-full px-3 text-[13px] font-bold whitespace-nowrap ${
				where.live ? "bg-ink text-panel-solid" : "bg-wash-strong text-ink"
			}`}
		>
			{where.label}
		</span>
	);
}

/**
 * Above every page: where you are, and the palette. The mock's incidents
 * chip is not built, and on this surface a control that does nothing is
 * worse than no control at all.
 */
function Topbar() {
	return (
		<div className="mb-6 flex flex-wrap items-center gap-2.5">
			<Where />
			<Palette />
		</div>
	);
}

const ENTRY =
	"flex h-11 items-center gap-2.5 rounded-full px-3.5 text-[14px] whitespace-nowrap lg:h-10";

function BadgeCount({ count }: { count: number }) {
	return count > 0 ? (
		<span className="ml-auto pl-2 font-heading text-[13px] font-bold">{count}</span>
	) : null;
}

function NavEntry({ entry, count }: { entry: Entry; count: number }) {
	const here = isUnder(entry, useLocation().pathname);
	const Icon = ICONS[entry.to] ?? LinesIcon;
	return (
		<Link
			to={entry.to}
			aria-current={here ? "page" : undefined}
			className={`${ENTRY} ${here ? "bg-wash-strong font-bold" : "hover:bg-wash"}`}
		>
			<Icon />
			{entry.label}
			<BadgeCount count={count} />
		</Link>
	);
}

function useCounts(): Record<Badge, number> {
	// Under the keys the pages read them by, so that the badges and the pages
	// are one cache and never disagree.
	const queue = useQuery({
		queryKey: ["operator-queue"],
		queryFn: () => get<QueueRow[]>("/api/operator/queue"),
	});
	const plan = useQuery({
		queryKey: ["plan"],
		queryFn: () => get<PlanState>("/api/operator/plan"),
	});
	return {
		yours: queue.data ? yours(queue.data, new Date()).length : 0,
		jobs: queue.data ? jobsOn(queue.data) : 0,
		plan: plan.data?.plan ? waitingForOwner(plan.data.plan, plan.data.asked).length : 0,
	};
}

function Nav({ counts }: { counts: Record<Badge, number> }) {
	const countOf = (entry: Entry) => (entry.badge ? counts[entry.badge] : 0);

	const { pathname } = useLocation();
	const inRecords = RECORDS.some((entry) => isUnder(entry, pathname));
	const [opened, setOpened] = useState(false);
	// The page you are on is never hidden from the menu.
	const open = opened || inRecords;
	return (
		<nav aria-label="Back office" className="flex flex-col gap-3">
			{GROUPS.map((group) => (
				<div key={group.items[0]?.to} className="flex flex-col gap-0.5">
					{group.label ? (
						<p className="px-3.5 pb-1 text-[12px] text-ink-muted">{group.label}</p>
					) : null}
					{group.items.map((entry) => (
						<NavEntry key={entry.to} entry={entry} count={countOf(entry)} />
					))}
				</div>
			))}
			<div className="flex flex-col gap-0.5">
				<button
					type="button"
					aria-expanded={open}
					disabled={inRecords}
					onClick={() => setOpened(!opened)}
					className={`${ENTRY} ${inRecords ? "" : "hover:bg-wash"}`}
				>
					<ChevronIcon className={`size-[18px] transition-transform ${open ? "" : "-rotate-90"}`} />
					Records
					<BadgeCount count={open ? 0 : RECORDS.reduce((sum, entry) => sum + countOf(entry), 0)} />
				</button>
				{open
					? RECORDS.map((entry) => <NavEntry key={entry.to} entry={entry} count={countOf(entry)} />)
					: null}
			</div>
		</nav>
	);
}

/** What stands beside every page: the menu, the hour and who you are. On a
 * phone it is folded behind a button in a bar that stays, and any change of
 * page folds it again. */
function Sidebar() {
	const me = useQuery({ queryKey: ["me"], queryFn: () => get<OperatorMe>("/api/operator/me") });
	const counts = useCounts();
	const { key } = useLocation();
	// The visit it was opened on: on the next one it is closed.
	const [openedOn, setOpenedOn] = useState<string | null>(null);
	const open = openedOn === key;
	const button = useRef<HTMLButtonElement>(null);
	useEffect(() => {
		if (!open) return;
		const onKey = (e: KeyboardEvent) => {
			if (e.key !== "Escape") return;
			setOpenedOn(null);
			button.current?.focus();
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, [open]);
	return (
		<aside className="sticky top-0 z-10 flex max-h-dvh flex-col bg-panel-solid px-4 shadow-[var(--shadow-hairline)] lg:h-screen lg:w-[236px] lg:shrink-0 lg:gap-6 lg:overflow-y-auto lg:bg-sidebar lg:px-3 lg:py-5 lg:shadow-none">
			<div className="flex shrink-0 items-center gap-2.5 py-2 lg:px-2 lg:py-0">
				<BrandMark className="size-10 shrink-0" />
				<div className="flex items-center gap-2 lg:flex-col lg:items-start lg:gap-1">
					<span className="font-heading text-[17px] leading-none font-extrabold">{APP_NAME}</span>
					<span className="rounded-full bg-ink px-2 py-0.5 text-[12px] leading-tight font-bold whitespace-nowrap text-panel-solid">
						Back office
					</span>
				</div>
				<button
					ref={button}
					type="button"
					aria-expanded={open}
					aria-controls="menu"
					onClick={() => setOpenedOn(open ? null : key)}
					className="ml-auto inline-flex h-11 items-center gap-2 rounded-full bg-wash px-3.5 text-[14px] font-medium lg:hidden"
				>
					<MenuIcon />
					Menu
					<BadgeCount count={open ? 0 : counts.yours + counts.plan} />
				</button>
			</div>
			<div
				id="menu"
				className={`${open ? "flex" : "hidden"} min-h-0 flex-1 flex-col gap-6 overflow-y-auto overscroll-contain pt-1 pb-5 lg:flex lg:overflow-visible lg:p-0`}
			>
				<Nav counts={counts} />
				<footer className="mt-auto flex flex-col gap-2.5 px-2">
					<HourPicker />
					{me.data ? (
						<p className="text-[13px] leading-snug">
							<span className="block truncate" title={me.data.email}>
								{me.data.email}
							</span>
							<span className="text-ink-muted">{me.data.role}</span>
						</p>
					) : null}
				</footer>
			</div>
		</aside>
	);
}

function Shell() {
	const { pathname } = useLocation();
	useEffect(() => {
		document.title = `${placeOf(pathname)} · Back office · ${APP_NAME}`;
	}, [pathname]);
	return (
		<div className="min-h-screen lg:flex">
			<a
				href="#page"
				className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-20 focus:rounded-full focus:bg-ink focus:px-5 focus:py-2.5 focus:text-[14px] focus:font-bold focus:text-panel-solid"
			>
				Skip to the page
			</a>
			<Sidebar />
			<main
				id="page"
				tabIndex={-1}
				className="min-w-0 flex-1 scroll-mt-16 px-4 py-6 outline-none sm:px-8 sm:py-8 lg:scroll-mt-0"
			>
				<div className="mx-auto max-w-[1148px]">
					<Topbar />
					<Routes>
						<Route path="/" element={<Today />} />
						{/* Its rows stand on Today since 2026-12-25. */}
						<Route path="/queue" element={<Navigate to="/" replace />} />
						{/* One list of people since 2026-12-25, under the lookup. */}
						<Route path="/accounts" element={<Navigate to="/people" replace />} />
						<Route path="/accounts/:id" element={<Account />} />
						<Route path="/review/:command/:subject" element={<Review />} />
						<Route path="/organisations" element={<Organisations />} />
						<Route path="/organisations/:id" element={<Organisation />} />
						<Route path="/trust" element={<Trust />} />
						<Route path="/people" element={<People />} />
						<Route path="/plan" element={<Plan />} />
						<Route path="/results" element={<Results />} />
						{/* Where the hours were until 2026-12-25. */}
						<Route path="/hours" element={<Navigate to="/results" replace />} />
						<Route path="/capacity" element={<Capacity />} />
						<Route path="/releases" element={<Releases />} />
						<Route path="/jobs" element={<Jobs />} />
						<Route path="/compliance" element={<Compliance />} />
						<Route path="/audit" element={<Audit />} />
						<Route path="/runbooks" element={<Runbooks />} />
						<Route path="/access" element={<Access />} />
						<Route path="/runbooks/:id" element={<RunbookPage />} />
						<Route path="*" element={<NotFound />} />
					</Routes>
				</div>
			</main>
		</div>
	);
}

export function App() {
	return (
		<QueryClientProvider client={queryClient}>
			<BrowserRouter>
				<Shell />
			</BrowserRouter>
		</QueryClientProvider>
	);
}
