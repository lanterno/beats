/**
 * Settings Page
 * Appearance, notifications, data export, API info, and developer tools.
 */

import { useQueryClient } from "@tanstack/react-query";
import {
	Download,
	FileJson,
	FileSpreadsheet,
	LayoutPanelTop,
	Palette,
	Rows3,
	Terminal,
	Upload,
} from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import { Link, useNavigationType, useSearchParams } from "react-router";
import { toast } from "sonner";
import { useProjects } from "@/entities/project";
import { describeError } from "@/shared/api";
import { config, publicApiBase } from "@/shared/config";
import {
	browserTimeZone,
	cn,
	DENSITIES,
	downloadFile,
	LAYOUTS,
	THEMES,
	todayIso,
	useTheme,
} from "@/shared/lib";
import { sessionToken } from "@/shared/session";
import {
	Button,
	buttonVariants,
	CodeBlock,
	Panel,
	type TabItem,
	TabPanel,
	Tabs,
} from "@/shared/ui";
import { AccountIdSection } from "./AccountIdSection";
import { ApiKeysSection } from "./ApiKeysSection";
import { AssistantsSection } from "./AssistantsSection";
import { AuthenticatorSection } from "./AuthenticatorSection";
import { CalendarSection } from "./CalendarSection";
import { ClosedServiceSection } from "./ClosedServiceSection";
import { CoachUsage } from "./CoachUsage";
import { DaemonPrivacySection } from "./DaemonPrivacySection";
import { DaemonSection } from "./DaemonSection";
import { EmailAddressesSection } from "./EmailAddressesSection";
import { GitHubSection } from "./GitHubSection";
import { GoogleHealthSection } from "./GoogleHealthSection";
import { describeImport, type ImportResult } from "./importSummary";
import { NameSection } from "./NameSection";
import { NudgesSection } from "./NudgesSection";
import { PasskeysSection } from "./PasskeysSection";
import { SignOutEverywhereSection } from "./SignOutEverywhereSection";
import { SingleSignOnSection } from "./SingleSignOnSection";
import { StaySignedInSection } from "./StaySignedInSection";
import { CHIP_BUTTON, HEADING, HEADING_ICON, LABEL, LEAD, LINKISH } from "./styles";
import { TimeImportSection } from "./TimeImportSection";
import { WebhooksSection } from "./WebhooksSection";

type SettingsTab = "appearance" | "notifications" | "integrations" | "daemon" | "security" | "data";

const TABS: readonly TabItem<SettingsTab>[] = [
	{ value: "appearance", label: "Appearance" },
	{ value: "notifications", label: "Notifications" },
	{ value: "integrations", label: "Integrations" },
	{ value: "daemon", label: "Daemon" },
	{ value: "security", label: "Security" },
	{ value: "data", label: "Data & API" },
];

/** A service that sent the browser back here with its answer (`useOAuthCallback`): the
 * section that takes it is under Integrations, and only an open tab is drawn. */
const cameBack = (params: URLSearchParams) =>
	["calendar", "github", "google-health"].some((name) => params.get(name) === "callback");

function isSettingsTab(value: string | null): value is SettingsTab {
	return TABS.some((t) => t.value === value);
}

export default function Settings() {
	const { data: projects } = useProjects();
	const queryClient = useQueryClient();
	const [importing, setImporting] = useState(false);
	const { theme, setTheme, density, setDensity, layout, setLayout } = useTheme();
	const [searchParams, setSearchParams] = useSearchParams();

	// The selected tab lives in the URL so a section can be linked to; an
	// unknown or absent `?tab=` reads as the first tab.
	const tabParam = searchParams.get("tab");
	const tab: SettingsTab = isSettingsTab(tabParam)
		? tabParam
		: cameBack(searchParams)
			? "integrations"
			: TABS[0].value;
	const setTab = (next: SettingsTab) => {
		// Alone: the code a service sent works once, and must not come back with the tab.
		setSearchParams({ tab: next }, { replace: true });
	};

	// A link to another tab, from the foot of this one or from the notice of new access, opens
	// it at its top. A tab that was pressed is in view, and going back keeps the place.
	const navigationType = useNavigationType();
	const tabsRef = useRef<HTMLDivElement>(null);
	const lastTab = useRef(tab);
	useLayoutEffect(() => {
		if (lastTab.current === tab) return;
		lastTab.current = tab;
		const above = (tabsRef.current?.getBoundingClientRect().top ?? 0) < 0;
		if (above && navigationType !== "POP") window.scrollTo(0, 0);
	}, [tab, navigationType]);

	// The address the Developer examples print: on the same-origin self-hosted
	// build the configured base is empty, which would read `curl /api/...`.
	const apiBase = publicApiBase(config.apiBaseUrl, window.location.origin);

	const downloadWithToast = async (url: string, filename: string) => {
		try {
			await downloadFile(url, filename);
			toast.success(`Downloaded ${filename}`);
		} catch {
			toast.error("Export failed");
		}
	};

	const handleExportCSV = (projectId?: string) => {
		// The file's days and times are those of `tz`, UTC's without one.
		const params = new URLSearchParams({ tz: browserTimeZone() });
		if (projectId) params.set("project_id", projectId);
		const suffix = projectId
			? `_${(projects ?? []).find((p) => p.id === projectId)?.name ?? "project"}`
			: "";
		const date = todayIso().replace(/-/g, "");
		downloadWithToast(`/api/export/csv/sessions?${params}`, `beats_sessions${suffix}_${date}.csv`);
	};

	const handleExportJSON = () => {
		const date = todayIso().replace(/-/g, "");
		downloadWithToast("/api/export/full", `beats_backup_${date}.json`);
	};

	const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
		const file = e.target.files?.[0];
		if (!file) return;
		setImporting(true);
		try {
			const formData = new FormData();
			formData.append("file", file);
			const token = sessionToken();
			// `tz` is the today an adjustment in the backup is checked against:
			// one dated today here may still be tomorrow in UTC.
			const tz = encodeURIComponent(browserTimeZone());
			const res = await fetch(`${apiBase}/api/export/import?tz=${tz}`, {
				method: "POST",
				headers: token ? { Authorization: `Bearer ${token}` } : {},
				body: formData,
			});
			if (!res.ok) {
				// The envelope's detail names what the import refused: a record
				// that does not parse, or a contract the stored adjustments forbid.
				const body = await res.json().catch(() => null);
				throw new Error(typeof body?.detail === "string" ? body.detail : undefined);
			}
			const { message, leftOut } = describeImport((await res.json()) as ImportResult);
			if (leftOut) toast.warning(message, { description: leftOut });
			else toast.success(message);
		} catch (err) {
			toast.error(`Import failed — ${describeError(err, "check the file format")}`);
		} finally {
			// A backup holds what nearly every page reads, so all of it is read again.
			void queryClient.invalidateQueries();
			setImporting(false);
			e.target.value = "";
		}
	};

	const activeProjects = (projects ?? []).filter((p) => !p.archived);

	return (
		<div className="max-w-3xl mx-auto px-6 py-8">
			<h1 className="font-heading text-[26px] font-extrabold tracking-[-0.01em] text-foreground mb-1">
				Settings
			</h1>
			{/* On the bare sky: the muted ink is 3:1 there, ink at 90 % reads. */}
			<p className="text-sm font-medium text-foreground/90 mb-6">
				Appearance, notifications, data export, and developer tools.
			</p>

			<div ref={tabsRef}>
				<Tabs
					tabs={TABS}
					value={tab}
					onChange={setTab}
					label="Settings sections"
					className="mb-8"
				/>
			</div>

			<TabPanel value="appearance" current={tab}>
				{/* Appearance — Theme */}
				<section className="mb-8">
					<h2 className={HEADING}>
						<Palette className={HEADING_ICON} />
						Theme
					</h2>
					<Panel padding="p-5">
						<div className="flex flex-wrap gap-2">
							{THEMES.map((t) => (
								<button
									type="button"
									key={t.id}
									onClick={() => setTheme(t.id)}
									aria-pressed={theme === t.id}
									className={`flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-bold transition-colors ${
										theme === t.id
											? "bg-accent text-accent-foreground"
											: "bg-secondary text-foreground hover:bg-sidebar-accent"
									}`}
								>
									<span
										className="w-3 h-3 rounded-full shrink-0"
										style={{ backgroundColor: t.sky }}
									/>
									{t.label}
								</button>
							))}
						</div>
					</Panel>
				</section>

				{/* Appearance — Density */}
				<section className="mb-8">
					<h2 className={HEADING}>
						<Rows3 className={HEADING_ICON} />
						Layout Density
					</h2>
					<Panel padding="p-5">
						<div className="flex flex-wrap gap-2">
							{DENSITIES.map((d) => (
								<button
									type="button"
									key={d.id}
									onClick={() => setDensity(d.id)}
									aria-pressed={density === d.id}
									className={`px-3.5 py-1.5 rounded-full text-xs font-bold transition-colors ${
										density === d.id
											? "bg-accent text-accent-foreground"
											: "bg-secondary text-foreground hover:bg-sidebar-accent"
									}`}
								>
									{d.label}
								</button>
							))}
						</div>
					</Panel>
				</section>

				{/* Appearance — Page layout */}
				<section className="mb-8">
					<h2 className={HEADING}>
						<LayoutPanelTop className={HEADING_ICON} />
						Page layout
					</h2>
					<Panel padding="p-5">
						<div className="flex flex-wrap gap-2">
							{LAYOUTS.map((l) => (
								<button
									type="button"
									key={l.id}
									onClick={() => setLayout(l.id)}
									aria-pressed={layout === l.id}
									className={`px-3.5 py-1.5 rounded-full text-xs font-bold transition-colors ${
										layout === l.id
											? "bg-accent text-accent-foreground"
											: "bg-secondary text-foreground hover:bg-sidebar-accent"
									}`}
								>
									{l.label}
								</button>
							))}
						</div>
						<p className="mt-3 text-[12.5px] text-muted-foreground">
							Boxes is a panel per section floating on the sky; one sheet is a single card per page,
							its sections parted by hairlines.
						</p>
					</Panel>
				</section>
			</TabPanel>

			<TabPanel value="notifications" current={tab}>
				<NudgesSection />
			</TabPanel>

			<TabPanel value="integrations" current={tab}>
				{/* Integrations — independent connection cards, two-up on wide screens. */}
				<div className="grid gap-x-6 md:grid-cols-2 items-start">
					<CalendarSection />
					<GitHubSection />
					<GoogleHealthSection />
					<ClosedServiceSection service="fitbit" />
					<ClosedServiceSection service="oura" />
				</div>
				<WebhooksSection />
				<AssistantsSection />
				<ApiKeysSection />
			</TabPanel>

			<TabPanel value="daemon" current={tab}>
				<DaemonSection />
				<DaemonPrivacySection />
			</TabPanel>

			<TabPanel value="security" current={tab}>
				<PasskeysSection />
				{/* Identities at sign-in providers */}
				<SingleSignOnSection />
				<AuthenticatorSection />
				<NameSection />
				<EmailAddressesSection />
				<StaySignedInSection />
				<SignOutEverywhereSection />
				<AccountIdSection />
			</TabPanel>

			<TabPanel value="data" current={tab}>
				{/* Data Export */}
				<section className="mb-8">
					<h2 className={HEADING}>
						<Download className={HEADING_ICON} />
						Data Export
					</h2>
					<Panel padding="px-5 py-1" className="divide-y divide-border">
						{/* CSV */}
						<div className="py-4">
							<div className="flex items-start gap-3">
								<FileSpreadsheet className="w-5 h-5 text-muted-foreground mt-0.5 shrink-0" />
								<div className="flex-1 min-w-0">
									<p className="text-sm font-bold text-foreground">Sessions CSV</p>
									<p className={cn(LEAD, "mt-0.5")}>
										Export sessions as a spreadsheet with date, project, start, end, duration,
										notes, and tags.
									</p>
									<div className="flex flex-wrap items-center gap-2 mt-3">
										<Button variant="secondary" size="sm" onClick={() => handleExportCSV()}>
											All sessions
										</Button>
										{activeProjects.map((p) => (
											<button
												type="button"
												key={p.id}
												onClick={() => handleExportCSV(p.id)}
												className={CHIP_BUTTON}
											>
												{p.name}
											</button>
										))}
									</div>
								</div>
							</div>
						</div>

						{/* JSON */}
						<div className="py-4">
							<div className="flex items-start gap-3">
								<FileJson className="w-5 h-5 text-muted-foreground mt-0.5 shrink-0" />
								<div className="flex-1 min-w-0">
									<p className="text-sm font-bold text-foreground">Full JSON Backup</p>
									<p className={cn(LEAD, "mt-0.5")}>
										Your projects with their contracts, your sessions, a day job's time off and
										balance adjustments, your clients and billing, and the notes assistants left.
										You can bring it back into this account or into a new one. Your daily health
										figures are in it too, but are not brought back. Weekly plans, webhooks and
										connections are not in it.
									</p>
									<Button variant="secondary" size="sm" onClick={handleExportJSON} className="mt-3">
										Download backup
									</Button>
								</div>
							</div>
						</div>
					</Panel>
				</section>

				<TimeImportSection />

				{/* Data Import */}
				<section className="mb-8">
					<h2 className={HEADING}>
						<Upload className={HEADING_ICON} />
						Data Import
					</h2>
					<Panel padding="p-5">
						<p className={cn(LEAD, "mb-3")}>
							Bring back a JSON backup, from this account or from another one. What it holds, but
							for health figures, goes in beside what is already here. A record that is here already
							takes the file's version, so importing a file twice doubles nothing.
						</p>
						<label
							className={cn(buttonVariants({ variant: "secondary", size: "sm" }), "cursor-pointer")}
						>
							<Upload />
							{importing ? "Importing..." : "Choose backup file"}
							<input
								type="file"
								accept=".json"
								onChange={handleImport}
								disabled={importing}
								className="hidden"
							/>
						</label>
					</Panel>
				</section>

				{/* Coach Usage */}
				<CoachUsage />

				{/* API Info */}
				<section className="mb-8">
					<h2 className={HEADING}>
						<Terminal className={HEADING_ICON} />
						Developer
					</h2>
					<Panel padding="px-5 py-1" className="divide-y divide-border">
						<div className="py-4">
							<p className={cn(LABEL, "mb-1.5")}>API Base URL</p>
							<code className="inline-block max-w-full break-all rounded-lg bg-secondary px-2.5 py-1 text-[13px] text-foreground font-code">
								{apiBase}
							</code>
						</div>
						<div className="py-4">
							<p className={cn(LABEL, "mb-2")}>Quick Start</p>
							<p className={cn(LEAD, "mb-2.5")}>
								A script of your own reads your figures with an API key, which you make at the end
								of{" "}
								<Link to="/settings?tab=integrations" className={LINKISH}>
									Integrations
								</Link>
								.
							</p>
							<CodeBlock
								label="Whether a timer runs"
								code={`curl ${apiBase}/api/v1/timer -H "Authorization: Bearer YOUR_API_KEY"`}
							/>
							{config.docsUrl && (
								<p className="mt-2.5">
									<a
										href={`${config.docsUrl}/api.html`}
										target="_blank"
										rel="noreferrer"
										className={LINKISH}
									>
										What a script can ask for
									</a>
								</p>
							)}
						</div>
					</Panel>
				</section>
			</TabPanel>
		</div>
	);
}
