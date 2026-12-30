/**
 * Mobile Header Component
 * Sticky top bar for mobile with hamburger menu and mini timer indicator.
 * The bar is a pill floating on the sky; the drawer is the sidebar panel.
 */

import {
	BarChart3,
	Briefcase,
	Building2,
	CalendarDays,
	Download,
	Layers,
	LogOut,
	Menu,
	Settings,
	X,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useCoachStatus } from "@/entities/coach";
import type { ProjectWithDuration } from "@/entities/project";
import { useAuth } from "@/features/auth";
import { APP_NAME, ASSISTANT_NAME } from "@/shared/config";
import { cn, formatSecondsToTime, parseUtcIso, useInstallPrompt } from "@/shared/lib";
import { signOut } from "@/shared/session";
import { AnimatedDigits, BrandMark, Pete, SyncStatus } from "@/shared/ui";
import { DeviceStatus } from "./DeviceStatus";
import { SidebarProjectList } from "./SidebarProjectList";
import { SidebarStats } from "./SidebarStats";
import { SidebarTimer, type TimerProps } from "./SidebarTimer";
import { useBillingBudgetAttention } from "./useBillingBudgetAttention";
import { useOrganisationAttention } from "./useOrganisationAttention";
import { useShowClients } from "./useShowClients";

interface MobileHeaderProps extends TimerProps {
	projects: ProjectWithDuration[];
}

const NAV = [
	{ to: "/projects", title: "Projects", Icon: Layers },
	// Only once there is someone or something to bill (`useShowClients`); with
	// a dot while a billing budget is used up (`useBillingBudgetAttention`).
	{ to: "/clients", title: "Clients", Icon: Briefcase },
	{ to: "/organisations", title: "Organisations", Icon: Building2 },
	{ to: "/plan", title: "Weekly Plan", Icon: CalendarDays },
	{ to: "/coach", title: ASSISTANT_NAME, Icon: Pete },
	{ to: "/insights", title: "Insights", Icon: BarChart3 },
	{ to: "/settings", title: "Settings", Icon: Settings },
] as const;

export function MobileHeader(props: MobileHeaderProps) {
	const [drawerOpen, setDrawerOpen] = useState(false);
	const navigate = useNavigate();
	const { user } = useAuth();
	const { canShow: canInstall, install, dismiss: dismissInstall } = useInstallPrompt();

	const { isRunning, elapsedSeconds, customStartTime, selectedProjectId, projects } = props;
	const showClients = useShowClients(projects);
	// Coach only on a server that can run it (`useCoachStatus`); until it has
	// answered, no Coach rather than one that comes and goes.
	const { configured: coachConfigured } = useCoachStatus();
	const nav = NAV.filter(
		(item) =>
			(item.to !== "/clients" || showClients) && (item.to !== "/coach" || coachConfigured === true),
	);
	const budgetUsedUp = useBillingBudgetAttention(showClients);
	const organisations = useOrganisationAttention();
	/** Why an item wears a dot, in words; undefined where it wears none. */
	const dotLabel = (to: string) =>
		to === "/clients" && budgetUsedUp
			? "Clients, a billing budget is used up"
			: to === "/organisations"
				? organisations?.label
				: undefined;
	const selectedProject = projects.find((p) => p.id === selectedProjectId);

	let totalSeconds = elapsedSeconds;
	if (customStartTime && isRunning) {
		const startDate = parseUtcIso(customStartTime);
		const now = new Date();
		totalSeconds = Math.floor((now.getTime() - startDate.getTime()) / 1000);
	}

	const showsTimer = isRunning && selectedProject !== undefined;
	const closeDrawer = () => setDrawerOpen(false);

	const handleLogout = async () => {
		closeDrawer();
		await signOut();
		navigate("/sign-in");
	};

	return (
		<>
			<header className="lg:hidden sticky top-3 z-50 mx-3 h-11 rounded-full bg-sidebar shadow-soft backdrop-blur-sm flex items-center justify-between pl-3 pr-4">
				<div className="flex items-center gap-2.5">
					<button
						type="button"
						onClick={() => setDrawerOpen(true)}
						aria-label="Open menu"
						aria-expanded={drawerOpen}
						className="grid place-items-center w-8 h-8 rounded-full text-sidebar-foreground hover:bg-secondary transition-colors"
					>
						<Menu className="w-5 h-5" />
					</button>
					<Link
						to="/app"
						className="flex items-center gap-2 whitespace-nowrap font-heading text-base font-extrabold tracking-[-0.01em] text-sidebar-foreground"
					>
						<BrandMark className="w-6 h-6 shrink-0" />
						{APP_NAME}
					</Link>
					{/* A phone has no room for its words beside the clock. */}
					<SyncStatus compact={showsTimer} />
				</div>

				{showsTimer && (
					<button
						type="button"
						onClick={() => setDrawerOpen(true)}
						aria-expanded={drawerOpen}
						className="flex items-center gap-2 h-8 rounded-full bg-secondary pl-2.5 pr-3 hover:bg-sidebar-accent transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
					>
						<span className="sr-only">
							Timer running on {selectedProject.name}, open the timer:{" "}
						</span>
						<span className="w-1.5 h-1.5 rounded-full bg-accent animate-pulse" />
						<span
							className="w-2 h-2 rounded-full shrink-0"
							style={{ backgroundColor: selectedProject.color }}
						/>
						<AnimatedDigits
							value={formatSecondsToTime(totalSeconds)}
							className="font-mono font-bold text-foreground text-xs"
						/>
					</button>
				)}
			</header>

			{/* Drawer overlay */}
			{drawerOpen && (
				<div className="lg:hidden fixed inset-0 z-[60]">
					<button
						type="button"
						aria-label="Close menu"
						className="absolute inset-0 w-full bg-veil backdrop-blur-xs"
						onClick={closeDrawer}
					/>
					<aside
						className={cn(
							"absolute top-3 left-3 bottom-3 w-72 max-w-[calc(100vw-1.5rem)] rounded-[1.625rem] bg-sidebar shadow-soft",
							"flex flex-col overflow-y-auto",
							"animate-in slide-in-from-left duration-200",
						)}
					>
						<div className="px-4 pt-5 pb-3 space-y-3">
							<div className="flex items-center justify-between px-1">
								<Link
									to="/app"
									onClick={closeDrawer}
									className="flex items-center gap-2.5 font-heading text-[22px] font-extrabold tracking-[-0.01em] leading-none text-sidebar-foreground"
								>
									<BrandMark className="w-7 h-7 shrink-0" />
									{APP_NAME}
								</Link>
								<button
									type="button"
									onClick={closeDrawer}
									aria-label="Close menu"
									className="grid place-items-center w-8 h-8 rounded-full text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
								>
									<X className="w-5 h-5" />
								</button>
							</div>
							{/* Named in words, unlike the desktop's row: a phone has no tooltip. */}
							<nav aria-label="Pages" className="grid grid-cols-2 gap-1.5">
								{nav.map(({ to, title, Icon }) => (
									<Link
										key={to}
										to={to}
										onClick={closeDrawer}
										className="relative flex items-center gap-1.5 h-9 min-w-0 px-2 rounded-full bg-secondary text-[12.5px] font-bold text-sidebar-foreground hover:bg-sidebar-accent transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
										aria-label={dotLabel(to)}
									>
										<Icon className="w-4 h-4 shrink-0 text-sidebar-foreground/70" />
										<span className="truncate">{title}</span>
										{dotLabel(to) && (
											<span
												aria-hidden="true"
												className="absolute top-0 right-0 w-2.5 h-2.5 rounded-full bg-destructive ring-2 ring-sidebar"
											/>
										)}
									</Link>
								))}
							</nav>
						</div>

						<div className="flex-1 px-4 pb-4 space-y-4">
							<SidebarTimer {...props} />
							<SidebarStats />
							<SidebarProjectList projects={projects} timer={props.controls} />
							<DeviceStatus />
						</div>

						{/* Install prompt */}
						{canInstall && (
							<div className="px-4 pb-2">
								<div className="flex items-center gap-2 rounded-full bg-secondary px-3 py-1.5">
									<button
										type="button"
										onClick={install}
										className="flex-1 flex items-center gap-2 text-xs font-bold text-sidebar-foreground hover:text-sidebar-primary transition-colors"
									>
										<Download className="w-3.5 h-3.5" />
										Install {APP_NAME}
									</button>
									<button
										type="button"
										onClick={dismissInstall}
										className="p-0.5 rounded-full text-sidebar-foreground/40 hover:text-sidebar-foreground transition-colors"
									>
										<X className="w-3 h-3" />
									</button>
								</div>
							</div>
						)}

						{/* User + Logout */}
						<div className="px-4 pt-1 pb-4">
							<div className="flex items-center justify-between gap-2">
								<span
									className="text-xs text-muted-foreground truncate min-w-0 pl-1"
									title={user?.email}
								>
									{user?.email}
								</span>
								<button
									type="button"
									onClick={handleLogout}
									className="grid place-items-center w-7 h-7 shrink-0 rounded-full text-sidebar-foreground/50 hover:text-sidebar-foreground hover:bg-secondary transition-colors"
									title="Sign out"
									aria-label="Sign out"
								>
									<LogOut className="w-3.5 h-3.5" />
								</button>
							</div>
						</div>
					</aside>
				</div>
			)}
		</>
	);
}
