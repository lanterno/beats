/**
 * Plan (docs/backoffice.md § The plan): what is tried, what waits for the
 * owner and what Claude is on, over one private file that Claude writes. It is
 * for reading: an answer is copied for the chat, and nothing here sends, posts
 * or changes anything. Plan text is a stranger's text on a site that can erase
 * accounts, so it is drawn as text alone, and a link says where it goes.
 */

import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { get } from "@/shared/api/client";
import type {
	PlanBet,
	Plan as PlanFile,
	PlanPlace,
	PlanState,
	PlanStep,
} from "@/shared/api/schema";
import { dayOf } from "@/shared/lib/format";
import {
	betSays,
	betScale,
	byWeek,
	doneSaid,
	holderOf,
	isResting,
	planHeadline,
	standsAt,
	waitingForOwner,
	waitsFor,
	weekWords,
	writtenWhen,
} from "@/shared/lib/plan";
import { Chip, Empty, Failed, Loading, Page, Pair, Panel, Prose } from "@/shared/ui";
import { CopyButton } from "@/shared/ui/Copy";

const WHO_WRITES: Record<PlanPlace["who_writes"], string> = {
	owner: "You write there, by hand.",
	claude_drafts: "Claude drafts, you send.",
	nobody: "Nobody writes there.",
};

/** The pill that opens and closes what it stands on. */
function OpenPill({ what = "" }: { what?: string }) {
	return (
		<span className="inline-flex h-9 shrink-0 items-center rounded-full bg-wash px-4 text-[14px] whitespace-nowrap">
			<span className="group-open/fold:hidden">Open{what}</span>
			<span className="hidden group-open/fold:inline">Close{what}</span>
		</span>
	);
}

const SUMMARY =
	"cursor-pointer list-none rounded-[var(--radius-tile)] [&::-webkit-details-marker]:hidden";

/** A panel that is closed until somebody opens it. */
function Fold({ title, note, children }: { title: string; note: string; children: ReactNode }) {
	return (
		<Panel>
			<details className="group/fold">
				<summary className={`flex items-center justify-between gap-4 px-6 py-4 ${SUMMARY}`}>
					<div className="min-w-0">
						<h2 className="font-heading text-[18px] font-bold">{title}</h2>
						<p className="text-[14px] text-ink-muted">{note}</p>
					</div>
					<OpenPill />
				</summary>
				<div className="pb-2">{children}</div>
			</details>
		</Panel>
	);
}

function Outside({ href, children }: { href: string; children: ReactNode }) {
	return (
		<a href={href} target="_blank" rel="noopener noreferrer" className="link text-[14px]">
			{children} ({new URL(href).hostname})
		</a>
	);
}

function Small({ children }: { children: ReactNode }) {
	return <p className="mb-1 text-[13px] text-ink-muted">{children}</p>;
}

/** Everything a step holds, which is what its reader needs to do it. */
function StepBody({ step, plan }: { step: PlanStep; plan: PlanFile }) {
	const place = plan.places.find((one) => one.id === step.place);
	const held = waitsFor(step, plan);
	const asks = step.holder === "owner" && step.state === "ready";
	return (
		<div className="mt-3 flex flex-col gap-4 rounded-[var(--radius-tile)] bg-wash p-4 text-[15px] leading-relaxed">
			<div>
				<Small>Why</Small>
				<p>{step.why}</p>
			</div>
			{held.length > 0 ? (
				<div>
					<Small>Waits for</Small>
					<ul className="list-disc pl-5">
						{held.map((title) => (
							<li key={title}>{title}</li>
						))}
					</ul>
				</div>
			) : null}
			{step.words.length > 0 ? (
				<div>
					<Small>The words, a part at a time</Small>
					<ul className="flex flex-col gap-2">
						{step.words.map((part) => (
							<li
								key={part.label}
								className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 rounded-[var(--radius-tile)] bg-panel-solid px-4 py-3"
							>
								<span className="min-w-0 flex-1 basis-60">
									<b className="block">{part.label}</b>
									<span className="break-words whitespace-pre-line">{part.text}</span>
								</span>
								<CopyButton text={part.text}>
									Copy<span className="sr-only"> {part.label}</span>
								</CopyButton>
							</li>
						))}
					</ul>
				</div>
			) : null}
			{step.facts.length > 0 ? (
				<div>
					<Small>Facts, for your own words</Small>
					<ul className="list-disc pl-5">
						{step.facts.map((fact) => (
							<li key={fact.text}>
								{fact.text}
								{fact.source ? (
									<span className="block text-[13px] break-words text-ink-muted">
										{fact.source}
									</span>
								) : null}
							</li>
						))}
					</ul>
				</div>
			) : null}
			{place ? (
				<div>
					<Small>
						{place.name}, rules read on {place.read_on}
					</Small>
					<ul className="list-disc pl-5">
						<li>{WHO_WRITES[place.who_writes]}</li>
						{place.rules.map((rule) => (
							<li key={rule}>{rule}</li>
						))}
					</ul>
				</div>
			) : null}
			{step.link ? (
				<p>
					<Outside href={step.link}>Open the page for it</Outside>
				</p>
			) : null}
			{asks && step.answers.length > 0 ? (
				<div>
					<Small>Your answer. A press copies it, and you paste it into the chat.</Small>
					<div className="flex flex-wrap gap-2">
						{step.answers.map((answer) => (
							<CopyButton
								key={answer.key}
								text={`${step.title}: ${answer.label}`}
								kind={answer.recommended ? "primary" : "secondary"}
							>
								{answer.label}
							</CopyButton>
						))}
					</div>
				</div>
			) : null}
		</div>
	);
}

function Waiting({ steps, plan }: { steps: PlanStep[]; plan: PlanFile }) {
	return (
		<Panel raised title="Waiting for you">
			{steps.length === 0 ? (
				<Empty title="Nothing is ready for you.">Claude brings the next thing.</Empty>
			) : (
				<ul className="px-6 pb-3">
					{steps.map((step) => (
						<li key={step.id} className="border-t border-hairline py-3">
							<details className="group/fold">
								<summary
									className={`flex flex-wrap items-center justify-between gap-x-4 gap-y-2 ${SUMMARY}`}
								>
									<b className="min-w-0 flex-1 basis-48 font-heading text-[16px]">{step.title}</b>
									<span className="flex items-center gap-3">
										<span className="text-[14px] whitespace-nowrap text-ink-muted">
											{step.minutes} min
										</span>
										<OpenPill what=" the step" />
									</span>
								</summary>
								<StepBody step={step} plan={plan} />
							</details>
						</li>
					))}
				</ul>
			)}
		</Panel>
	);
}

function Line({ at, said, above }: { at: number; said: string; above: boolean }) {
	return (
		<>
			<span className="absolute -top-1 h-4 w-0.5 bg-ink" style={{ left: `${at}%` }} />
			<span
				className={`absolute -translate-x-1/2 text-[12px] whitespace-nowrap text-ink-muted ${above ? "-top-6" : "top-3"}`}
				style={{ left: `${at}%` }}
			>
				{said}
			</span>
		</>
	);
}

function BetCard({ bet }: { bet: PlanBet }) {
	const at = betScale(bet);
	return (
		<li className="rounded-[var(--radius-tile)] bg-wash px-5 py-4">
			<h3 className="font-heading text-[16px] font-bold">{bet.title}</h3>
			<p className="text-[14px] text-ink-muted">{bet.whom}</p>
			<p className="mt-2 text-[14px]">
				<b className="font-heading text-[28px] leading-none">{bet.now ?? "–"}</b> {bet.count}, since{" "}
				{bet.counts_from}
			</p>
			<div className="relative mt-8 mb-8 h-2 rounded-full bg-track">
				<span
					className="absolute inset-y-0 left-0 rounded-full bg-data"
					style={{ width: `${at.now}%` }}
				/>
				{at.stop === null ? null : (
					<Line at={at.stop} said={`stop under ${bet.stop}`} above={false} />
				)}
				<Line at={at.go} said={`go on at ${bet.go}`} above />
			</div>
			<p className="text-[14px] leading-relaxed">{betSays(bet)}</p>
		</li>
	);
}

function Roadmap({ plan, today }: { plan: PlanFile; today: string }) {
	return (
		<ol className="px-6">
			{byWeek(plan, today).map((step) => {
				const { said, tone } = standsAt(step, plan);
				return (
					<li key={step.id} className="border-t border-hairline py-2.5">
						<details className="group/step">
							<summary
								className={`flex flex-wrap items-center gap-x-4 gap-y-1 text-[14px] hover:bg-wash ${SUMMARY}`}
							>
								<b className="min-w-0 flex-1 basis-full md:basis-72">{step.title}</b>
								<span className="text-ink-muted md:w-36">{weekWords(step, today)}</span>
								<span className="text-ink-muted md:w-28">{holderOf(step)}</span>
								<span className="whitespace-nowrap text-ink-muted md:w-14">
									{step.minutes ? `${step.minutes} min` : ""}
								</span>
								{/* Where it stands can be a whole sentence of Claude's. */}
								<span className="ml-auto md:ml-0 md:w-48 [&>span]:rounded-[14px] [&>span]:whitespace-normal">
									<Chip tone={tone === "yours" ? "warn" : tone === "done" ? "good" : "quiet"}>
										{said}
									</Chip>
								</span>
							</summary>
							<StepBody step={step} plan={plan} />
						</details>
					</li>
				);
			})}
		</ol>
	);
}

function TheWords({ plan }: { plan: PlanFile }) {
	return (
		<ul className="px-6">
			{plan.words.map((said) => (
				<li
					key={said.id}
					className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 border-t border-hairline py-3"
				>
					<div className="min-w-0 flex-1 basis-60">
						<p className="text-[13px] text-ink-muted">{said.label}</p>
						<p className="text-[15px] leading-relaxed break-words whitespace-pre-line">
							{said.text}
						</p>
						{said.proof ? (
							<p className="text-[13px] break-words text-ink-muted">Shown true by {said.proof}</p>
						) : null}
					</div>
					<CopyButton text={said.text}>
						Copy<span className="sr-only"> {said.label}</span>
					</CopyButton>
				</li>
			))}
		</ul>
	);
}

function Places({ places }: { places: PlanPlace[] }) {
	return (
		<ul className="px-6">
			{places.map((place) => (
				<li key={place.id} className="border-t border-hairline py-3 text-[15px] leading-relaxed">
					<b className="font-heading">{place.name}</b>
					<p className="text-[14px] text-ink-muted">
						{WHO_WRITES[place.who_writes]} Read on {place.read_on}.
						{place.not_before ? ` Not before ${place.not_before}.` : ""}
					</p>
					<ul className="list-disc pl-5">
						{place.rules.map((rule) => (
							<li key={rule}>{rule}</li>
						))}
					</ul>
					{place.url ? <Outside href={place.url}>Open it</Outside> : null}
				</li>
			))}
		</ul>
	);
}

function WithOthers({ plan }: { plan: PlanFile }) {
	const held = plan.steps.filter((step) => step.holder !== "owner" && step.state === "ready");
	return (
		<Panel title="With Claude and others">
			{held.length === 0 ? (
				<Prose>Nobody else is on anything.</Prose>
			) : (
				<ul className="px-6 pb-3">
					{held.map((step) => (
						<li key={step.id} className="border-t border-hairline py-2.5 text-[15px]">
							<b>{holderOf(step)}</b>
							<p>
								{step.title}
								{step.stands ? `. ${step.stands}` : ""}
							</p>
						</li>
					))}
				</ul>
			)}
		</Panel>
	);
}

function Written({ plan }: { plan: PlanFile }) {
	const today = dayOf(new Date().toISOString());
	const waiting = waitingForOwner(plan);
	return (
		<Page
			title={planHeadline(plan, today)}
			lead={`Claude wrote this plan ${writtenWhen(plan, today)}. It asks at most ${plan.minutes_a_week} minutes of you in a week.`}
		>
			<Waiting steps={isResting(plan, today) ? waiting.slice(0, 1) : waiting} plan={plan} />
			{plan.bets.length > 0 ? (
				<Panel
					title="What we are trying"
					note="Each has a count, and its lines stand from the first reading on."
				>
					<ul className="grid grid-cols-1 gap-3 px-6 pt-1 pb-5 md:grid-cols-2">
						{plan.bets.map((bet) => (
							<BetCard key={bet.id} bet={bet} />
						))}
					</ul>
				</Panel>
			) : null}
			<Pair>
				<WithOthers plan={plan} />
				<Panel title="This week">
					{plan.note.map((line) => (
						<p key={line} className="px-6 pb-1.5 text-[15px] leading-relaxed">
							{line}
						</p>
					))}
					<p className="px-6 pb-5 text-[14px] text-ink-muted">{plan.figures.join(" · ")}</p>
				</Panel>
			</Pair>
			<Fold title="The whole roadmap" note={`${doneSaid(plan)}. Press a step to read it.`}>
				<Roadmap plan={plan} today={today} />
			</Fold>
			<Fold title="The words" note="What we say, approved once.">
				<TheWords plan={plan} />
			</Fold>
			<Fold title="Places" note="Who writes there, and their rules.">
				<Places places={plan.places} />
			</Fold>
		</Page>
	);
}

export function Plan() {
	const { data, error, refetch } = useQuery({
		queryKey: ["plan"],
		queryFn: () => get<PlanState>("/api/operator/plan"),
		// Claude writes it while this page stands open in another window.
		refetchOnWindowFocus: true,
	});
	if (error) return <Failed error={error} onRetry={() => refetch()} />;
	if (!data) return <Loading />;
	if (data.plan) return <Written plan={data.plan} />;
	if (data.problem === "unreachable")
		return (
			<Page
				title="The plan could not be fetched."
				lead="Cloud Storage did not answer. The plan is still there: try again in a minute."
			>
				{null}
			</Page>
		);
	if (data.problem === "unreadable")
		return (
			<Page
				title="The plan cannot be read."
				lead="The file is there and is not a plan this page knows. Tell Claude: it was written by hand, or for another release."
			>
				{null}
			</Page>
		);
	return (
		<Page
			title="There is no plan yet."
			lead={
				data.available
					? "Ask Claude for one in the chat. It shows up here once it is written."
					: "This deployment was given no place to read one from."
			}
		>
			{null}
		</Page>
	);
}
