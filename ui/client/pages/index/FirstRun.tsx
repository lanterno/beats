/**
 * FirstRun — the home page of an account with no session yet: one question, one name, three
 * kinds, and the clock runs. A day job is asked three things more, since its balance needs
 * them from the first day; everything else about a project waits on its own page.
 *
 * Somebody with projects already sees those with a play button and is not asked, and may log a
 * session that is over in place of running the clock. Somebody an
 * organisation has, and who has no project, is told first that an admin there gives them one:
 * they would otherwise make a private project, and their team would never see the hours.
 */

import { useQueryClient } from "@tanstack/react-query";
import { Loader2, Play } from "lucide-react";
import { type ReactNode, type SyntheticEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { canAdminister, useInvitations, useMemberships } from "@/entities/organisation";
import {
	firstDayJobWrite,
	LoadingSpinner,
	type ProjectKind,
	type ProjectWithDuration,
	projectKeys,
	toProject,
	useCreateProject,
	useHolidayRegions,
} from "@/entities/project";
import { sessionKeys } from "@/entities/session";
import { QuickLog } from "@/features/quick-log";
import { ProjectTimerButton, type TimerControls } from "@/features/timer";
import { describeError, organisationsRootKey } from "@/shared/api";
import { browserTimeZone, cn, countryOfTimeZone } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";

const KINDS: { value: ProjectKind; label: string; description: string }[] = [
	{ value: "day_job", label: "Day job", description: "You owe hours, and may have worked more" },
	{ value: "freelance", label: "Freelance", description: "Work a client pays you for" },
	{ value: "side_project", label: "Side project", description: "Anything else you give time to" },
];

const LABEL = "block text-sm font-bold text-foreground mb-1.5";
const FIELD =
	"w-full rounded-xl bg-secondary py-2.5 px-3.5 text-base text-foreground placeholder:text-muted-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent aria-invalid:ring-2 aria-invalid:ring-destructive/60 aria-invalid:focus:ring-[3px] aria-invalid:focus:ring-accent";
const LINK = "font-bold text-accent-ink underline underline-offset-[3px]";

/** The value of the region select for a day job that follows the whole country's calendar. */
const WHOLE_COUNTRY = "-";
const HOURS_IN_A_WEEK = 168;

export function FirstRun({
	projects,
	timer,
}: {
	/** The projects somebody could start on: none on most new accounts. */
	projects: ProjectWithDuration[];
	timer: TimerControls | null;
}) {
	const memberships = useMemberships();
	const invitations = useInvitations();
	// The project just made is in the list before its timer runs: the question stays until then.
	const [starting, setStarting] = useState(false);
	const waitsForProjects =
		projects.length === 0 &&
		((memberships.data ?? []).some((m) => !m.leftAt) || (invitations.data ?? []).length > 0);
	useKeepReading(waitsForProjects);

	if (projects.length > 0 && !starting) return <PickProject projects={projects} timer={timer} />;
	// Which question comes first hangs on these; a read that failed asks as if there were none.
	// The first answer only: a read that failed is loading again at every later try.
	if (!memberships.isFetched || !invitations.isFetched) {
		return <LoadingSpinner message="Loading your projects..." />;
	}

	const mine = (memberships.data ?? []).filter((m) => !m.leftAt);
	const invited = invitations.data ?? [];
	const ownTime = mine.length > 0 || invited.length > 0;
	return (
		<Frame>
			{ownTime && (
				<Panel padding="p-5 sm:p-6">
					<h2 className="font-heading text-lg font-extrabold text-foreground">
						Work for{" "}
						{[...new Set([...mine, ...invited].map((m) => m.organisation.name))].join(", ")}
					</h2>
					<ul className="mt-2 space-y-2 text-sm text-foreground leading-relaxed">
						{mine.map(({ organisation, role }) => (
							<li key={organisation.id}>
								{canAdminister(role) ? (
									<>
										You run {organisation.name}: its projects, and who is on them, are made on{" "}
										<Link to={`/organisations/${organisation.id}`} className={LINK}>
											its page
										</Link>
										.
									</>
								) : (
									<>
										An admin at {organisation.name} gives you its projects. They then show here by
										themselves, ready to start.
									</>
								)}
							</li>
						))}
						{invited.map(({ organisation, expiresAt }) => (
							<li key={`${organisation.id}-${expiresAt}`}>
								An invitation from {organisation.name} is waiting.{" "}
								<Link to="/organisations" className={LINK}>
									See it first
								</Link>
								: once you have joined, an admin there gives you its projects.
							</li>
						))}
					</ul>
				</Panel>
			)}
			<FirstProject timer={timer} ownTime={ownTime} starting={starting} onStarting={setStarting} />
		</Frame>
	);
}

/** An admin gives a project from elsewhere, and nothing else on this page would hear of it. */
function useKeepReading(on: boolean) {
	const queryClient = useQueryClient();
	useEffect(() => {
		if (!on) return;
		const read = () => {
			if (document.hidden) return;
			queryClient.invalidateQueries({ queryKey: projectKeys.list() });
			queryClient.invalidateQueries({ queryKey: organisationsRootKey });
		};
		const every = setInterval(read, 30_000);
		document.addEventListener("visibilitychange", read);
		return () => {
			clearInterval(every);
			document.removeEventListener("visibilitychange", read);
		};
	}, [on, queryClient]);
}

function Frame({ children }: { children: ReactNode }) {
	return <div className="max-w-xl mx-auto px-4 sm:px-6 py-8 sm:py-14 space-y-5">{children}</div>;
}

function PickProject({
	projects,
	timer,
}: {
	projects: ProjectWithDuration[];
	timer: TimerControls | null;
}) {
	return (
		<Frame>
			<Panel padding="p-5 sm:p-7">
				<h1 className="font-heading text-2xl font-extrabold text-foreground">
					What are you working on?
				</h1>
				<p className="mt-1 text-sm text-muted-foreground">
					Press play and the clock runs. Stop it when you are done.
				</p>
				<ul className="mt-4">
					{projects.map((project) => (
						<li
							key={project.id}
							className="flex items-center gap-3 border-t border-border first:border-t-0 py-2.5"
						>
							<span
								className="w-2.5 h-2.5 rounded-full shrink-0"
								style={{ backgroundColor: project.color }}
								aria-hidden="true"
							/>
							<Link
								to={`/project/${project.id}`}
								className="flex-1 min-w-0 truncate text-[15px] font-bold text-foreground hover:text-accent-ink"
							>
								{project.name}
							</Link>
							{project.organisation && (
								<span className="text-xs font-medium text-muted-foreground truncate max-w-[40%]">
									{project.organisation.name}
								</span>
							)}
							<ProjectTimerButton project={project} timer={timer} className="w-9 h-9" />
						</li>
					))}
				</ul>
			</Panel>
			<QuickLog label="Log a past session" />
		</Frame>
	);
}

type Fault = "name" | "hours" | "country" | "region";

const FAULTS: Record<Fault, string> = {
	name: "Give it a name.",
	hours: "Between 0 and 168 hours.",
	country: "Pick the country your holidays follow.",
	region: "Pick one: the holidays differ.",
};

function FirstProject({
	timer,
	ownTime,
	starting,
	onStarting,
}: {
	timer: TimerControls | null;
	ownTime: boolean;
	starting: boolean;
	onStarting: (starting: boolean) => void;
}) {
	const queryClient = useQueryClient();
	const createProject = useCreateProject();
	const { data: regions } = useHolidayRegions();
	const [name, setName] = useState("");
	const [kind, setKind] = useState<ProjectKind>("side_project");
	const [hours, setHours] = useState("40");
	// Null until picked: the browser's time zone stands in for it, once the list has come.
	const [pickedCountry, setPickedCountry] = useState<string | null>(null);
	const [region, setRegion] = useState("");
	const [faults, setFaults] = useState<Fault[]>([]);
	const formRef = useRef<HTMLFormElement>(null);

	const zone = browserTimeZone();
	const guess = zone ? countryOfTimeZone(zone) : undefined;
	const country = pickedCountry ?? (regions?.some((r) => r.code === guess) ? (guess ?? "") : "");
	const parts = regions?.find((r) => r.code === country)?.subdivisions ?? [];
	const isDayJob = kind === "day_job";

	const handleSubmit = async (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		if (starting) return;
		const found: Fault[] = [];
		if (!name.trim()) found.push("name");
		if (isDayJob) {
			const weekly = Number(hours);
			if (hours.trim() === "" || !(weekly >= 0 && weekly <= HOURS_IN_A_WEEK)) found.push("hours");
			// Without the list (an API that did not answer) the job is made without a calendar.
			if (regions && !country) found.push("country");
			if (parts.length > 0 && !region) found.push("region");
		}
		setFaults(found);
		if (found.length > 0) {
			formRef.current?.querySelector<HTMLElement>(`[name="${found[0]}"]`)?.focus();
			return;
		}
		onStarting(true);
		try {
			const project = await createProject.mutateAsync({
				name: name.trim(),
				...(isDayJob
					? firstDayJobWrite({
							weeklyHours: Number(hours),
							holidayCountry: country,
							holidaySubdivision: region === WHOLE_COUNTRY ? "" : region,
						})
					: { kind }),
			});
			if (await timer?.play(toProject(project).id)) {
				// The session now open makes this another page.
				await queryClient.invalidateQueries({ queryKey: sessionKeys.all });
			}
		} catch {
			// Said under the button, from the mutation.
		}
		onStarting(false);
	};

	const said = (fault: Fault) =>
		faults.includes(fault) ? (
			<p id={`first-${fault}-fault`} role="alert" className="mt-1 text-xs text-destructive-ink">
				{FAULTS[fault]}
			</p>
		) : null;
	const invalid = (fault: Fault) =>
		faults.includes(fault)
			? { "aria-invalid": true, "aria-describedby": `first-${fault}-fault` }
			: {};

	return (
		<Panel padding="p-5 sm:p-7">
			<form ref={formRef} onSubmit={handleSubmit} noValidate className="space-y-5">
				<div>
					<h1 className="font-heading text-2xl font-extrabold text-foreground">
						<label htmlFor="first-name">
							{ownTime ? "And for time of your own?" : "What are you working on?"}
						</label>
					</h1>
					{ownTime && (
						<p className="mt-1 text-sm text-muted-foreground">
							What you start here is yours alone. No organisation sees it.
						</p>
					)}
					<input
						id="first-name"
						name="name"
						value={name}
						onChange={(e) => setName(e.target.value)}
						autoFocus={!ownTime}
						autoComplete="off"
						placeholder="Its name"
						{...invalid("name")}
						className={cn(FIELD, "mt-3")}
					/>
					{said("name")}
				</div>

				<fieldset>
					<legend className="sr-only">What kind of work is it?</legend>
					<div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
						{KINDS.map((k) => (
							<label
								key={k.value}
								className={cn(
									"flex sm:flex-col items-baseline sm:items-start gap-x-2 rounded-2xl px-3.5 py-2.5 cursor-pointer transition-colors has-focus-visible:ring-2 has-focus-visible:ring-ring",
									kind === k.value
										? "bg-sidebar-accent text-foreground shadow-[inset_0_0_0_2px_hsl(var(--accent))]"
										: "bg-secondary text-foreground hover:bg-sidebar-accent",
								)}
							>
								<input
									type="radio"
									name="kind"
									value={k.value}
									checked={kind === k.value}
									onChange={() => setKind(k.value)}
									className="sr-only"
								/>
								<span className="text-sm font-bold whitespace-nowrap">{k.label}</span>
								<span className="text-xs text-muted-foreground leading-snug">{k.description}</span>
							</label>
						))}
					</div>
				</fieldset>

				{isDayJob && (
					<div className="space-y-4">
						<div>
							<label htmlFor="first-hours" className={LABEL}>
								Hours you owe a week
							</label>
							<input
								id="first-hours"
								name="hours"
								type="number"
								inputMode="decimal"
								min={0}
								max={HOURS_IN_A_WEEK}
								step="any"
								value={hours}
								onChange={(e) => setHours(e.target.value)}
								{...invalid("hours")}
								className={cn(FIELD, "font-mono font-bold max-w-32")}
							/>
							{said("hours")}
						</div>
						{regions && (
							<div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
								<div>
									<label htmlFor="first-country" className={LABEL}>
										Public holidays of
									</label>
									<select
										id="first-country"
										name="country"
										value={country}
										onChange={(e) => {
											setPickedCountry(e.target.value);
											setRegion("");
										}}
										{...invalid("country")}
										className={FIELD}
									>
										<option value="">Pick a country</option>
										{regions.map((r) => (
											<option key={r.code} value={r.code}>
												{r.name}
											</option>
										))}
									</select>
									{said("country")}
								</div>
								{parts.length > 0 && (
									<div>
										<label htmlFor="first-region" className={LABEL}>
											Canton, state or region
										</label>
										<select
											id="first-region"
											name="region"
											value={region}
											onChange={(e) => setRegion(e.target.value)}
											{...invalid("region")}
											className={FIELD}
										>
											<option value="">Pick one</option>
											{parts.map((p) => (
												<option key={p.code} value={p.code}>
													{p.name}
												</option>
											))}
											<option value={WHOLE_COUNTRY}>None: the whole country's alone</option>
										</select>
										{said("region")}
									</div>
								)}
							</div>
						)}
						<p className="text-xs text-muted-foreground leading-relaxed">
							Your balance starts today at zero. Hours from before, your vacation and changes of
							contract go on the project's page, whenever you like.
						</p>
					</div>
				)}

				<div>
					<Button type="submit" size="lg" disabled={starting} className="w-full">
						{starting ? (
							<Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
						) : (
							<Play className="w-3.5 h-3.5" fill="currentColor" aria-hidden="true" />
						)}
						Start the clock
					</Button>
					{createProject.error != null && (
						<p role="alert" className="mt-2 text-sm text-destructive-ink">
							{describeError(createProject.error, "The project could not be made.")}
						</p>
					)}
				</div>
				<p className="text-sm text-muted-foreground">
					Tracked your time somewhere else?{" "}
					<Link to="/settings?tab=data" className={LINK}>
						Bring your hours along
					</Link>
					.
				</p>
				{!ownTime && (
					<p className="text-sm text-muted-foreground">
						Here for a team?{" "}
						<Link to="/organisations" className={LINK}>
							Make an organisation
						</Link>
						.
					</p>
				)}
			</form>
		</Panel>
	);
}
