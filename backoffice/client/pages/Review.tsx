/**
 * Review before acting: what a command will change, who notices and whether
 * it can be taken back — read before anything is typed, and on a page of its
 * own so the dangerous act is never the easiest thing on a list of accounts
 * (docs/backoffice.md § The line, § Commands).
 *
 * What will change comes from `POST /commands/{name}/preview`, which passes
 * the runner's own gates and writes nothing, so a mistyped id or a window
 * already queued is answered here rather than after an address is typed. The
 * "after" column, who notices and whether it can be undone are fixed text
 * per command (shared/commands.ts): the API cannot answer them without
 * running the thing.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router";
import { OperatorApiError } from "@/shared/api/client";
import { type CommandResult, previewCommand, runCommand } from "@/shared/api/commands";
import type { CommandPreview } from "@/shared/api/schema";
import {
	type CommandField,
	type CommandSpec,
	commandSpec,
	endsFor,
	FAMILIES,
	familyOf,
	fieldsOf,
	noticesOf,
	ON_THE_RECORD,
	startingArgs,
	unanswered,
} from "@/shared/commands";
import { plainMessage } from "@/shared/lib/errors";
import { handedOver } from "@/shared/lib/handover";
import { useSettled } from "@/shared/lib/useSettled";
import {
	buttonClass,
	Chip,
	Empty,
	Facts,
	Id,
	Loading,
	Page,
	Panel,
	Prose,
	Table,
	TextField,
} from "@/shared/ui";

/** A 422 from the preview: the arguments do not parse yet. It is the form
 * talking, not a failure, so the form stays and says what is wrong. */
const isRefusal = (error: unknown): boolean =>
	error instanceof OperatorApiError && error.statusCode === 422;

/** What a refused preview says, sorted by where the page shows it. */
export interface Refusal {
	/** The API's reason, in its own words, beside each box it names. */
	byField: Record<string, string>;
	/** Reasons that name no box here: a rule on the arguments as a whole
	 * (a pause's end too far out), or an argument the form has no box for. */
	general: string[];
	/** A required box is still empty. Only then does the page ask to "fill
	 * in the fields above": pydantic's "Field required" beside an empty box
	 * says less. */
	incomplete: boolean;
}

const blank = (value: unknown): boolean =>
	value === undefined || value === null || String(value).trim() === "";

/**
 * Reads the envelope's `fields` (api/src/beats/api/errors.py) against the
 * form: a path's first part is the argument, so `affected.1` is the
 * affected box. Anything but a 422 is not a refusal of the arguments and
 * reads as none.
 */
export function refusalOf(
	error: unknown,
	fields: CommandField[],
	args: Record<string, unknown>,
): Refusal {
	const refusal: Refusal = { byField: {}, general: [], incomplete: false };
	if (!(error instanceof OperatorApiError) || error.statusCode !== 422) return refusal;
	if (error.fields.length === 0) {
		refusal.general.push(error.message);
		return refusal;
	}
	const declared = new Set(fields.map((field) => field.key));
	for (const problem of error.fields) {
		const key = problem.path.split(".")[0] ?? "";
		if (!declared.has(key)) refusal.general.push(problem.message);
		else if (problem.type === "missing" && blank(args[key])) refusal.incomplete = true;
		else refusal.byField[key] ??= problem.message;
	}
	return refusal;
}

/** A day and minute, as the operator reads an instant. */
const minute = (iso: string | null | undefined): string =>
	typeof iso === "string" && iso ? iso.slice(0, 16).replace("T", " ") : "—";

/** When the act would run: a dash until a preview has said, since "at once" of
 * an erasure that waits seven days is the one thing not to read here. */
export function whenOf(preview: Pick<CommandPreview, "runs_after"> | undefined): string {
	if (!preview) return "—";
	return preview.runs_after ? `Runs from ${minute(preview.runs_after)} UTC` : "At once";
}

/** Whether an act that ended in an error may have happened all the same: the
 * API refuses with a 4xx, and anything else is an answer that was lost. */
export const maybeDone = (error: unknown): boolean =>
	!(error instanceof OperatorApiError && error.statusCode < 500);

/** Whether an act found everything as it was to make it, which is allowed and
 * on the record: lifting a pause that ended by itself. */
export const changedNothing = (done: CommandResult | undefined): boolean =>
	done !== undefined &&
	!("queued" in done) &&
	JSON.stringify(done.before) === JSON.stringify(done.after);

/** What happened, in the place of the button that was pressed: it takes the
 * focus that button had, so that a screen reader says it and the next Tab goes
 * on from here. */
function Outcome({ children }: { children: ReactNode }) {
	const said = useRef<HTMLDivElement>(null);
	useEffect(() => said.current?.focus(), []);
	return (
		// biome-ignore lint/a11y/useSemanticElements: a fieldset is for boxes to fill in, and this holds none
		<div ref={said} role="group" aria-label="What happened" tabIndex={-1} className="outline-none">
			{children}
		</div>
	);
}

/** The API's reason for one box, under it. */
function Problem({ id, message }: { id: string; message: string | undefined }) {
	return message ? (
		<p id={id} className="mt-1 text-[13px] text-persimmon-ink">
			{message}
		</p>
	) : null;
}

/** The buttons of one box, in place of typing. */
function Buttons({
	label,
	options,
}: {
	label: string;
	options: Array<{ label: string; chosen: boolean; choose: () => void }>;
}) {
	return (
		// biome-ignore lint/a11y/useSemanticElements: a fieldset cannot be a rounded flex track across browsers
		<div role="group" aria-label={label}>
			<p className="text-[13px] text-ink-muted">{label}</p>
			<div className="mt-1 flex flex-wrap gap-2">
				{options.map((option) => (
					<button
						key={option.label}
						type="button"
						aria-pressed={option.chosen}
						onClick={option.choose}
						className={`inline-flex min-h-10 items-center rounded-full px-4 py-1.5 text-left text-[14px] ${
							option.chosen ? "bg-wash-strong font-bold" : "bg-wash hover:bg-wash-strong"
						}`}
					>
						{option.label}
					</button>
				))}
			</div>
		</div>
	);
}

function Choices({
	field,
	value,
	onChange,
}: {
	field: CommandField;
	value: unknown;
	onChange: (value: unknown) => void;
}) {
	const several = Array.isArray(value) ? value : [];
	return (
		<Buttons
			label={field.label}
			options={(field.options ?? []).map((option) => {
				const chosen = field.many ? several.includes(option.value) : value === option.value;
				return {
					label: option.label,
					chosen,
					choose: () =>
						onChange(
							!field.many
								? option.value
								: chosen
									? several.filter((v) => v !== option.value)
									: [...several, option.value],
						),
				};
			})}
		/>
	);
}

/** Which end is chosen is kept by its name: pressed again on a page left open,
 * it is that long from now and not from when the page opened. */
function Ends({ field, onChange }: { field: CommandField; onChange: (value: string) => void }) {
	const [{ ends, chosen }] = useState(() => endsFor(field, new Date()));
	const [picked, setPicked] = useState(chosen);
	return (
		<Buttons
			label={field.label}
			options={ends.map((end, i) => ({
				label: end.label,
				chosen: i === picked,
				choose: () => {
					setPicked(i);
					onChange(end.at(new Date()).toISOString());
				},
			}))}
		/>
	);
}

function Fields({
	fields,
	args,
	problems,
	onChange,
}: {
	fields: CommandField[];
	args: Record<string, unknown>;
	problems: Record<string, string>;
	onChange: (key: string, value: unknown) => void;
}) {
	return (
		<div className="flex flex-wrap items-start gap-4 px-6 pb-5">
			{fields.map((field) => {
				const problem = problems[field.key];
				const said = `problem-${field.key}`;
				return field.kind === "checkbox" ? (
					<div key={field.key} className="max-w-[22rem]">
						<label className="flex items-start gap-2 text-[14px]">
							<input
								type="checkbox"
								checked={Boolean(args[field.key])}
								onChange={(e) => onChange(field.key, e.target.checked)}
								aria-invalid={problem ? true : undefined}
								aria-describedby={problem ? said : undefined}
								className="mt-0.5 size-4 accent-[var(--leaf)]"
							/>
							<span>
								{field.label}
								{field.hint ? (
									<span className="block text-[13px] text-ink-muted">{field.hint}</span>
								) : null}
							</span>
						</label>
						<Problem id={said} message={problem} />
					</div>
				) : field.kind === "choice" || field.kind === "until" ? (
					<div key={field.key} className="w-full">
						{field.kind === "until" ? (
							<Ends field={field} onChange={(value) => onChange(field.key, value)} />
						) : (
							<Choices
								field={field}
								value={args[field.key]}
								onChange={(value) => onChange(field.key, value)}
							/>
						)}
						{field.hint ? <p className="mt-1 text-[13px] text-ink-muted">{field.hint}</p> : null}
						<Problem id={said} message={problem} />
					</div>
				) : (
					<div
						key={field.key}
						className={field.kind === "number" ? "w-36" : "min-w-[16rem] flex-1"}
					>
						<TextField
							label={field.label}
							value={String(args[field.key] ?? "")}
							type={field.kind === "day" ? "date" : undefined}
							inputMode={field.kind === "number" ? "numeric" : undefined}
							onChange={(e) => onChange(field.key, e.target.value)}
							aria-invalid={problem ? true : undefined}
							aria-describedby={problem ? said : undefined}
						/>
						{field.hint ? <p className="mt-1 text-[13px] text-ink-muted">{field.hint}</p> : null}
						<Problem id={said} message={problem} />
					</div>
				);
			})}
		</div>
	);
}

/** The acts available on this subject, so one can be swapped for another
 * without going back. */
function Pick({ spec, subject, chosen }: { spec: CommandSpec; subject: string; chosen: string }) {
	// What was handed over goes along: clearing one network's slow-down is
	// not clearing everyone's.
	const { search, state } = useLocation();
	return (
		// biome-ignore lint/a11y/useSemanticElements: a fieldset cannot be a rounded flex track across browsers
		<div
			role="group"
			aria-label="What do you want to do?"
			className="flex flex-wrap gap-1 px-6 pb-4"
		>
			{familyOf(spec).map((other) => (
				<Link
					key={other.name}
					to={{ pathname: `/review/${other.name}/${subject}`, search }}
					state={state}
					aria-current={other.name === chosen ? "true" : undefined}
					className={`inline-flex h-9 items-center rounded-full px-3.5 text-[14px] ${
						other.name === chosen ? "bg-wash-strong font-bold" : "hover:bg-wash"
					}`}
				>
					{other.title}
				</Link>
			))}
		</div>
	);
}

export function Review() {
	const { command = "", subject = "" } = useParams();
	// One review per command and subject. Moving to another (a Pick link)
	// keeps this route mounted, and without the key its typed fields and its
	// finished act would carry over to a command that has not run.
	return <CommandReview key={`${command}/${subject}`} />;
}

function CommandReview() {
	const { command = "", subject = "" } = useParams();
	const spec = commandSpec(command);
	const queryClient = useQueryClient();
	// A box marked `linked` may take its value from the URL (a device to
	// revoke): it names what is acted on, and a crafted link fills nothing
	// that is said or decided. The network key a sign-up slow-down covers
	// may not be in a URL at all, so it is handed over in navigation state
	// (shared/lib/handover.ts): it goes with the act as it came, and is not a
	// box to edit.
	const [search] = useSearchParams();
	const handed = handedOver(search, useLocation().state);
	const oneNetwork = Boolean(handed?.network);
	const [args, setArgs] = useState<Record<string, unknown>>(() =>
		spec ? startingArgs(spec, subject, (key) => search.get(key), oneNetwork) : {},
	);
	const family = FAMILIES[spec?.family ?? "account"];
	const fields = spec ? fieldsOf(spec, subject, oneNetwork) : [];
	const [typed, setTyped] = useState("");

	// Previewed with the arguments as they stand, once typing has stopped:
	// the route validates them exactly as the act will, so an unfilled field
	// comes back 422 and that is the page's own "there is more to fill in",
	// not a failure. Settled, or every keystroke would be a request.
	const sentArgs = spec ? { ...requestArgs(spec, subject, args, oneNetwork), ...handed } : {};
	const settledArgs = useSettled(sentArgs);
	const readAgain = () => {
		for (const key of [
			"account",
			"account-audit",
			"operator-jobs",
			"attention",
			"controls",
			"operator-queue",
			"erasure-requests",
			"organisation",
			"organisations",
			"organisation-audit",
		]) {
			queryClient.invalidateQueries({ queryKey: [key] });
		}
	};
	const act = useMutation({
		mutationFn: (reviewed: Record<string, unknown> | undefined) =>
			runCommand(command, spec ? actArgs(spec, sentArgs, reviewed) : sentArgs, typed || undefined),
		onSuccess: readAgain,
		onError: (error) => {
			if (maybeDone(error)) readAgain();
			// "Now" is the one place on this page that can say whether it happened.
			// And a refusal can be about what was read: a status post goes over the
			// version its review saw, and would be refused for as long as that stays.
			queryClient.invalidateQueries({ queryKey: ["preview", command, subject] });
		},
	});
	const preview = useQuery({
		queryKey: ["preview", command, subject, settledArgs],
		queryFn: () => previewCommand(command, settledArgs),
		// Not once the act has run: "Now" is the state it found, and read
		// again, as when the network comes back, the table would claim that the
		// account was always in the state the act just put it in.
		enabled: Boolean(spec && subject && handed) && !act.data,
		retry: false,
		// The subject's "Now" stays on screen while the next preview loads.
		placeholderData: keepPreviousData,
	});

	// Only the first preview blanks the page. A later one loads under the
	// form, or the field being typed in would unmount, and lose focus, each
	// time typing stops; `previewed` below keeps the act shut meanwhile.
	const answered = useRef(false);
	if (!preview.isPending) answered.current = true;

	if (!spec) {
		return (
			<Page title="No such command" back={{ to: "/people", label: "Back to people" }}>
				<Panel>
					<Empty title="This page reviews a command.">
						Open an account, or Limits and abuse, and choose one of its acts.
					</Empty>
				</Panel>
			</Page>
		);
	}

	const back = family.back(subject);

	if (handed === null) {
		return (
			<Page title="Start again from where you chose this" back={back}>
				<Panel>
					<Empty title="This page arrived without what it was handed.">
						The network a sign-up slow-down covers is handed to this page by Limits and abuse, and
						is never in an address, so a new tab or a copied link arrives without it. Choose it
						there again.
					</Empty>
				</Panel>
			</Page>
		);
	}

	if (preview.isPending && !answered.current) return <Loading />;
	const refusal = refusalOf(preview.error, fields, args);
	// Anything but a refusal of the arguments: a subject that does not
	// resolve, a store that did not answer. It is said beside the form, not
	// instead of it — an account id half typed into a field is a 404 until
	// it is whole, and the field must stay there to finish it.
	const failed = preview.error && !isRefusal(preview.error) ? preview.error : null;

	const before = (preview.data?.before ?? {}) as Record<string, unknown>;
	// Until a preview has answered (the arguments are refused, or it failed)
	// there is no subject to read, and an empty `before` read as one would
	// say "Active" or "Running" of anything.
	const known = preview.data !== undefined;
	// `describe()` answers {exists: false} for an account that is not there.
	// A command that asks for the email never gets this far — looking the
	// address up is what 404s — but one that asks for nothing would, and the
	// change table would read the absence as a live, active account.
	const missing = before.exists === false;
	const done = act.data;
	// A windowed command answers {queued, job}; an inline one answers its
	// audit row. Both mean it worked, and they are read differently.
	const job = done && "queued" in done ? done.job : null;
	const queued = job !== null;
	const unchanged = changedNothing(done);
	const unsure = act.isError && maybeDone(act.error);
	// Once queued, the job's own time, and not that of a window from the review.
	const when = typeof job?.run_after === "string" ? { runs_after: job.run_after } : preview.data;
	const blocked = preview.data?.already_queued === true;
	const needsTyping = preview.data?.confirmation_required === true;
	const withId = preview.data?.confirm_with_id === true;
	/** An account whose id is what has to be typed. */
	const hidden = needsTyping && withId && spec.family === "account";
	// The act runs only what was reviewed: typing has settled, and the
	// preview has answered for these arguments — not still loading, and not
	// the previous one kept on screen meanwhile.
	const previewed =
		!preview.isPending &&
		!preview.isPlaceholderData &&
		JSON.stringify(sentArgs) === JSON.stringify(settledArgs);
	const incomplete = refusal.incomplete || unanswered(fields, args);
	const ready =
		previewed &&
		!incomplete &&
		!preview.error &&
		!blocked &&
		!done &&
		(!needsTyping || typed.trim().length > 0);

	return (
		<Page
			title={
				queued
					? "Queued. It runs when its window ends."
					: unchanged
						? "Nothing changed. It stood like this already."
						: done
							? "Done. Here is what changed."
							: unsure
								? "This may have happened all the same."
								: "Check what will change, then do it."
			}
			back={back}
			lead={
				queued ? (
					"Until then it waits on Jobs and windows, where you can still cancel it. The audit records it when it runs."
				) : unchanged ? (
					"That you did it is on the record."
				) : done ? (
					"It is on the record, and its page already shows it."
				) : unsure ? (
					<>
						No answer came back. Look before you press again: what stands now is read again below,
						and{" "}
						{preview.data?.window_days ? (
							<Link to="/jobs" className="link">
								Jobs and windows
							</Link>
						) : (
							<Link to="/audit" className="link">
								the audit
							</Link>
						)}{" "}
						has it if it was done.
					</>
				) : spec.subjectless ? (
					"Nothing has happened yet."
				) : (
					<>
						{/* Never what is to be typed below: read off the page, it would prove
						nothing. */}
						Acting on {hidden ? "the account ending " : null}
						<Id>{hidden ? subject.slice(-6) : subject}</Id>. Nothing has happened yet.
					</>
				)
			}
		>
			{/* In the order they are read, so on a narrow screen the changes stand
			above the button that makes them. On a wide one they stand beside it:
			the second row takes what the taller column leaves. */}
			<div className="grid grid-cols-1 gap-[18px] lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] lg:grid-rows-[auto_1fr] lg:items-start">
				<Panel title="What do you want to do?" className="lg:col-start-1">
					<Pick spec={spec} subject={subject} chosen={command} />
					<Prose>{spec.about}</Prose>
					{fields.length > 0 && !done ? (
						<Fields
							fields={fields}
							args={args}
							problems={refusal.byField}
							onChange={(key, value) => setArgs({ ...args, [key]: value })}
						/>
					) : null}
				</Panel>

				<Panel
					raised
					title={unchanged ? "How it stands" : done ? "What it changed" : "What will change"}
					className="lg:col-start-2 lg:row-span-2 lg:row-start-1"
				>
					{missing ? (
						<Empty title="Nothing to show.">The subject does not resolve.</Empty>
					) : (
						<>
							<Table
								head={["What", "Now", "After"]}
								rows={spec.changes(before, { ...args, ...handed }, subject).map((row) => [
									row.what,
									// An id has no place to break, and would push what comes after it off
									// the panel; a word keeps room to stand whole.
									<span
										key="now"
										className="inline-block min-w-[4.75rem] wrap-anywhere text-ink-muted"
									>
										{known ? row.now : "—"}
									</span>,
									<span key="after" className="font-bold">
										{row.after}
									</span>,
								])}
								empty={<Empty title="Nothing to show." />}
							/>
							<Facts
								items={[
									["When", whenOf(when)],
									...(when?.runs_after
										? ([["You can stop it until", `${minute(when.runs_after)} UTC`]] as Array<
												[string, string]
											>)
										: []),
									["Who notices", noticesOf(spec, before, subject)],
									["Can you undo it", spec.undo],
									["On the record", ON_THE_RECORD],
								]}
							/>
							{spec.grave ? (
								<div className="px-6 pb-5">
									<Chip tone="owed">This one is hard to take back</Chip>
								</div>
							) : null}
						</>
					)}
				</Panel>

				<Panel
					raised
					danger={spec.grave}
					title={done ? "What happened" : "Do it"}
					className="lg:col-start-1"
				>
					{done ? (
						<Outcome>
							<Facts
								items={[
									["Command", spec.title],
									...(spec.subjectless
										? []
										: ([["Subject", <Id key="s">{subject}</Id>]] as Array<[string, ReactNode]>)),
									[
										"Where it is",
										queued
											? `Queued, runs from ${minute(when?.runs_after)} UTC`
											: "Done, and on the record",
									],
								]}
							/>
							<div className="flex flex-wrap gap-2 px-6 pt-1 pb-5">
								<Link to={back.to} className={buttonClass("primary")}>
									{back.label}
								</Link>
								<Link to={queued ? "/jobs" : "/audit"} className={buttonClass("secondary")}>
									{queued ? "See it in jobs and windows" : "See it in the audit"}
								</Link>
							</div>
						</Outcome>
					) : missing ? (
						<div className="px-6 pb-5">
							<p className="text-[15px] font-bold">{family.missing}</p>
							<p className="mt-1 text-[14px] text-ink-muted">
								Nothing here will act on it. Check it against where it came from.
							</p>
							<Link to={back.to} className={`${buttonClass("secondary")} mt-3`}>
								{back.label}
							</Link>
						</div>
					) : blocked ? (
						<div className="px-6 pb-5">
							<p className="text-[15px] font-bold">This is already queued.</p>
							<p className="mt-1 text-[14px] text-ink-muted">
								One window at a time, by design. Cancel the one waiting before queueing another.
							</p>
							<Link to="/jobs" className={`${buttonClass("secondary")} mt-3`}>
								Open jobs and windows
							</Link>
						</div>
					) : (
						<div className="px-6 pb-5">
							{needsTyping ? (
								<div className="mb-3 max-w-[26rem]">
									<TextField
										label={family.typedLabel(subject, withId)}
										value={typed}
										onChange={(e) => setTyped(e.target.value)}
										autoComplete="off"
										spellCheck={false}
									/>
									<p className="mt-1 text-[13px] text-ink-muted">
										{withId && spec.family === "account"
											? "Another account carries the same address, so typing it would not say which you mean. Take the id from what brought you here, not from this page."
											: "Typed from what you already know about the subject, never offered here."}
									</p>
								</div>
							) : null}
							<div className="flex flex-wrap items-center gap-3">
								<button
									type="button"
									disabled={!ready || act.isPending}
									onClick={() => act.mutate(preview.data?.before)}
									className={buttonClass(spec.grave ? "danger" : "primary")}
								>
									{act.isPending ? "Working…" : spec.action}
								</button>
								<Link to={back.to} className={buttonClass("secondary")}>
									Leave it as it is
								</Link>
								{incomplete ? (
									<span className="text-[14px] text-ink-muted">
										Fill in the fields above first.
									</span>
								) : needsTyping && !typed.trim() ? (
									<span className="text-[14px] text-ink-muted">Type it to confirm.</span>
								) : null}
							</div>
							{refusal.general.map((reason) => (
								<p key={reason} className="mt-3 text-[14px] text-persimmon-ink">
									{reason}
								</p>
							))}
							{failed ? (
								<div role="alert" className="mt-3 flex flex-wrap items-center gap-3">
									<p className="min-w-0 flex-1 text-[14px] text-persimmon-ink">
										{plainMessage(failed)}
									</p>
									<button
										type="button"
										onClick={() => preview.refetch()}
										className={buttonClass("secondary")}
									>
										Check again
									</button>
								</div>
							) : null}
							{act.error ? (
								<p role="alert" className="mt-3 text-[14px] text-persimmon-ink">
									{plainMessage(act.error)}
								</p>
							) : null}
						</div>
					)}
				</Panel>
			</div>
		</Page>
	);
}

/** Everything the review sends for a command: the arguments that name its
 * subject — none for a subjectless command, which makes its subject and
 * whose route's is a placeholder — and its own fields as `sent` reads them. */
/**
 * What the act sends: the arguments the review previewed, and what the spec
 * says the act carries from the preview's "now" (`reviewed`) — the status
 * file's generation, so a post made after the review is refused rather than
 * replaced unseen. Nothing else in "now" rides along, and a version the
 * preview did not answer is left out for the API to refuse.
 */
export function actArgs(
	spec: CommandSpec,
	previewed: Record<string, unknown>,
	before: Record<string, unknown> | null | undefined,
): Record<string, unknown> {
	const carried: Record<string, unknown> = {};
	for (const key of spec.reviewed ?? []) {
		const value = before?.[key];
		if (value !== undefined && value !== null) carried[key] = value;
	}
	return { ...previewed, ...carried };
}

export function requestArgs(
	spec: CommandSpec,
	subject: string,
	args: Record<string, unknown>,
	oneNetwork = false,
): Record<string, unknown> {
	const named = spec.subjectless ? {} : FAMILIES[spec.family].named(subject);
	return { ...named, ...sent(fieldsOf(spec, subject, oneNetwork), args) };
}

/** Only the fields this command declares, with empty boxes left out so the
 * API reads them as their defaults: "the platform's default" for a limit
 * rather than zero, the fixed all-clear for a status message, no parts for
 * `affected`. A null would be refused wherever the default is not None.
 * A number box holding something that is not a number goes as typed, for
 * the API to refuse; read as NaN it would go as null, and a slow-down of
 * "1,000" would arrive as a pause. */
function sent(fields: CommandField[], args: Record<string, unknown>): Record<string, unknown> {
	const out: Record<string, unknown> = {};
	for (const field of fields) {
		const value = args[field.key];
		if (field.kind === "checkbox") out[field.key] = Boolean(value);
		else if (value === undefined || value === null || String(value).trim() === "") continue;
		else if (field.options?.some((o) => o.unsent && o.value === value)) continue;
		else if (field.kind === "number" && Number.isFinite(Number(value)))
			out[field.key] = Number(value);
		else out[field.key] = value;
	}
	return out;
}

export { sent };
