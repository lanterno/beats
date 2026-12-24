import { type ReactNode, useCallback, useEffect, useState } from "react";
import { APP_NAME } from "../brand.ts";
import { WEB_URL } from "../config.ts";
import { ask, useNow, useStored } from "../lib/browser.ts";
import { clock, dayOf, duration, minutesBetween, timeFrom } from "../lib/time.ts";
import type { Ask, Paused } from "../messages.ts";
import { earliestStart } from "../tracker/local.ts";
import type { Project, View } from "../tracker/types.ts";
import { BrandMark, Icon } from "../ui/icons.tsx";
import { EndedAt } from "./EndedAt.tsx";
import { NewProject } from "./NewProject.tsx";
import { Projects } from "./Projects.tsx";
import { StartedEarlier } from "./StartedEarlier.tsx";
import { Today } from "./Today.tsx";
import { Week } from "./Week.tsx";

/** So long that a timer was most likely forgotten: twelve hours. */
const LEFT_ON = 12 * 3_600_000;

/** Ask for a change. False when it was refused, which the popup then says. */
export type Act = (message: Ask) => Promise<boolean>;

export function Popup() {
	const stored = useStored("view", "paused");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		void ask({ type: "refresh" });
	}, []);

	const act = useCallback<Act>(async (message) => {
		setBusy(true);
		setError(null);
		const answer = await ask(message);
		if (!answer.ok) setError(answer.error);
		setBusy(false);
		return answer.ok;
	}, []);

	const view = stored?.view;
	return (
		<>
			<header className="head">
				<BrandMark />
				<h1>{APP_NAME}</h1>
				<button
					type="button"
					className="round"
					aria-label="Settings"
					title="Settings"
					onClick={() => chrome.runtime.openOptionsPage()}
				>
					<Icon name="settings" />
				</button>
			</header>
			<main aria-busy={busy}>
				{(error ?? view?.notice) && (
					<p className="panel said error" role="alert">
						{error ?? view?.notice}
					</p>
				)}
				{view ? (
					<Tracker view={view} paused={stored.paused} act={act} busy={busy} />
				) : (
					stored && <Waiting />
				)}
			</main>
			{view && <Foot view={view} />}
		</>
	);
}

function Waiting() {
	return <p className="panel said soft">Reading your account…</p>;
}

function Tracker({
	view,
	paused,
	act,
	busy,
}: {
	view: View;
	paused: Paused | undefined;
	act: Act;
	busy: boolean;
}) {
	const now = useNow(view.running !== null);
	const projects = new Map(view.projects.map((p) => [p.id, p]));
	const { running } = view;
	const leftOn = running !== null && now - running.start >= LEFT_ON;
	// The timer whose start is being moved, by the start it had: another one closes it.
	const [moving, setMoving] = useState<number | null>(null);
	const earliest = running ? earliestStart(running, view.sessions ?? view.today) : 0;
	// An account is asked for today's sessions alone, and one from yesterday is not in them.
	const canMove =
		running !== null &&
		!leftOn &&
		running.start - earliest >= 60_000 &&
		(view.mode === "local" || dayOf(running.start) === dayOf(now));

	if (view.offered.length === 0 && !view.running) {
		return (
			<section className="panel first">
				<h2>What are you working on?</h2>
				<NewProject act={act} busy={busy} start autoFocus />
				{view.mode === "local" && (
					<p className="soft">Your time is kept in this browser. No account needed.</p>
				)}
			</section>
		);
	}
	return (
		<>
			<Timer
				view={view}
				paused={paused}
				projects={projects}
				now={now}
				act={act}
				busy={busy}
				onEarlier={canMove && moving !== running.start ? () => setMoving(running.start) : null}
			/>
			{canMove && moving === running.start && (
				<StartedEarlier
					start={running.start}
					earliest={earliest}
					busy={busy}
					onSave={(at) => act({ type: "start-earlier", at })}
					onClose={() => setMoving(null)}
				/>
			)}
			{view.mode === "local" && running && leftOn && (
				<LeftOn start={running.start} now={now} act={act} busy={busy} />
			)}
			<Projects view={view} act={act} busy={busy} />
			<Today view={view} projects={projects} now={now} act={act} busy={busy} />
			<Week view={view} projects={projects} now={now} act={act} busy={busy} />
		</>
	);
}

interface TimerProps {
	view: View;
	paused: Paused | undefined;
	projects: Map<string, Project>;
	now: number;
	act: Act;
	busy: boolean;
	/** Ask when it really began; null where that cannot be put right here. */
	onEarlier: (() => void) | null;
}

/** The one card that never moves: what runs and Stop, or what ran last and Start. */
function Timer({ view, paused, projects, now, act, busy, onEarlier }: TimerProps) {
	const { running } = view;
	// A pause is a break in a day. By the next one the timer was simply stopped.
	const onBreak =
		!running && paused && view.offered.includes(paused.projectId) && dayOf(paused.at) === dayOf(now)
			? paused
			: null;
	const id = running?.projectId ?? onBreak?.projectId ?? view.last;
	const project = id ? projects.get(id) : undefined;
	return (
		<section className="panel timer" aria-label="Timer">
			<div className="grow">
				<div className={running ? "on" : "on soft"}>
					<Dot color={project?.color} />
					<span className="truncate">{project?.name ?? "A project"}</span>
				</div>
				<div className={running ? "figures clock" : "figures clock soft"} role="timer">
					{clock(running ? now - running.start : 0)}
				</div>
				<p className="soft">
					{running
						? `since ${timeFrom(now, running.start)}`
						: onBreak
							? `paused at ${timeFrom(now, onBreak.at)}`
							: "nothing running"}
				</p>
				{onEarlier && (
					<button type="button" className="link" onClick={onEarlier}>
						Started earlier?
					</button>
				)}
			</div>
			{running ? (
				<div className="pair">
					<button
						type="button"
						className="btn primary"
						disabled={busy}
						onClick={() => act({ type: "stop" })}
					>
						<Icon name="stop" /> Stop
					</button>
					<button
						type="button"
						className="btn"
						disabled={busy}
						onClick={() => act({ type: "pause" })}
					>
						<Icon name="pause" /> Pause
					</button>
				</div>
			) : (
				id && (
					<button
						type="button"
						className="btn primary"
						aria-label={`${onBreak ? "Go on with" : "Start"} ${project?.name}`}
						disabled={busy}
						onClick={() => act({ type: "start", projectId: id })}
					>
						<Icon name="play" /> {onBreak ? "Go on" : "Start"}
					</button>
				)
			)}
		</section>
	);
}

/** Said of a timer nobody has stopped all day, with what most likely puts it right. */
function LeftOn({
	start,
	now,
	act,
	busy,
}: {
	start: number;
	now: number;
	act: Act;
	busy: boolean;
}) {
	// The latest it can have ended is when this was opened, or the slider would move.
	const [opened, setOpened] = useState<number | null>(null);
	return (
		<section className="panel" aria-label="Left on?">
			<div className="heading">
				<span>On for {duration(minutesBetween(start, now))}. Did you forget it?</span>
				{opened === null && (
					<button type="button" className="link" onClick={() => setOpened(now)}>
						Correct it
					</button>
				)}
			</div>
			{opened !== null && (
				<EndedAt start={start} end={opened} busy={busy} onSave={(at) => act({ type: "stop", at })}>
					<button
						type="button"
						className="link danger"
						disabled={busy}
						onClick={() => act({ type: "discard" })}
					>
						Delete it
					</button>
					<button type="button" className="link" onClick={() => setOpened(null)}>
						It is right
					</button>
				</EndedAt>
			)}
		</section>
	);
}

export function Dot({ color }: { color: string | undefined }) {
	return <span className="dot" style={{ background: color ?? "var(--track)" }} />;
}

/** The minutes so far of a timer that started on a day `day` accepts. */
export function minutesOn(view: View, day: (at: number) => boolean, now: number): number {
	const { running } = view;
	return running && day(running.start) ? minutesBetween(running.start, now) : 0;
}

export function Heading({ title, children }: { title: string; children?: ReactNode }) {
	return (
		<div className="heading">
			<h2>{title}</h2>
			{children}
		</div>
	);
}

export function Total({ minutes }: { minutes: number }) {
	return <span className="figures">{duration(minutes)}</span>;
}

function Foot({ view }: { view: View }) {
	return (
		<footer className="soft">
			{view.mode === "local" ? (
				<>
					<span>Kept in this browser</span>
					<button type="button" className="link" onClick={() => chrome.runtime.openOptionsPage()}>
						Connect an account
					</button>
				</>
			) : (
				<>
					<span>Kept in your account</span>
					<a href={WEB_URL} target="_blank" rel="noreferrer">
						Open {APP_NAME}
					</a>
				</>
			)}
		</footer>
	);
}
